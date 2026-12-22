"""Shared saved-address retrieval and parsing for Swiggy Food and Zomato MCP servers."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from mcp import ClientSession
from pydantic import BaseModel, Field

from bhookh.auth.models import Platform, compute_address_badge
from bhookh.mcp.policy import is_tool_allowed
from bhookh.models.comparison import DeliveryLocation

MAX_ADDRESS_PAGES = 20
MAX_BUILDING_NAME_LEN = 48

_UNIT_PREFIX_RE = re.compile(
    r"^(?:"
    r"(?:flat|apt|apartment\s*no\.?|house|h\.?\s*no\.?|door(?:\s*no\.?)?|room|unit|suite|"
    r"shop|plot|wing|block|tower|floor|flr|no\.?|#)\b[\s.:#-]*[a-z0-9/-]*"
    r"|\d+(?:st|nd|rd|th)?\s*(?:floor|flr)"
    r"|(?:ground|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|"
    r"basement|mezzanine)\s*(?:floor|flr)"
    r"|[a-z0-9]+\s*(?:wing|block|tower|floor|flr)"
    r"|[a-z]?\s*-?\s*\d+[a-z]?(?:[/-]\d+[a-z]?)?"
    r")$",
    re.IGNORECASE,
)

_PIN_CODE_RE = re.compile(r"\b\d{6}\b")

_BUILDING_KEYWORD_RE = re.compile(
    r"\b(?:"
    r"apartments?|residency|enclave|heights|towers?|society|chs|c\.h\.s\.?|"
    r"tech\s*park|business\s*park|it\s*park|park|plaza|gardens?|complex|campus|"
    r"villas?|estates?|manor|court|palace|meadows|woods|greens|arcade|mall|"
    r"chambers|condominiums?|hostel|hotel|suites|bhavan|niwas|sadan|kunj"
    r")\b",
    re.IGNORECASE,
)

_TAIL_GEO_TOKENS: frozenset[str] = frozenset(
    {
        "india",
        "karnataka",
        "maharashtra",
        "tamil nadu",
        "telangana",
        "delhi",
        "new delhi",
        "uttar pradesh",
        "haryana",
        "gujarat",
        "west bengal",
        "kerala",
        "rajasthan",
        "madhya pradesh",
        "punjab",
        "chandigarh",
        "goa",
        "andhra pradesh",
        "bihar",
        "odisha",
        "assam",
        "jharkhand",
        "uttarakhand",
        "himachal pradesh",
        "chhattisgarh",
    }
)

_ENVELOPE_KEYS: tuple[str, ...] = (
    "addresses",
    "saved_addresses",
    "items",
    "data",
    "result",
    "results",
)
_NESTED_LIST_KEYS: tuple[str, ...] = (
    "addresses",
    "saved_addresses",
    "items",
    "results",
)
_LABEL_KEYS: tuple[str, ...] = (
    "addressTag",
    "label",
    "annotation",
    "tag",
    "addressCategory",
    "type",
    "name",
)
_ADDRESS_TEXT_KEYS: tuple[str, ...] = (
    "addressLine",
    "location_name",
    "address",
    "formatted_address",
    "address_line",
    "fullAddress",
)
_NUMBERED_LINE_RE = re.compile(
    r"^\s*\d+\.\s*(?:\[(?P<category>[^\]]+)\]\s*)?(?P<body>.+?)(?:\s*\(ID:\s*(?P<addr_id>[^)]+)\))?\s*$"
)


class AddressSelectionResult(BaseModel):
    """Canonical outcome returned by :func:`resolve_delivery_location`.

    Attributes:
        selected: Unambiguously resolved delivery address, or ``None`` if empty,
            stale explicit ID, or ambiguous.
        ambiguous_candidates: Matching candidate addresses when ``address_hint`` matched 2+ entries.
        used_default: ``True`` when resolved via platform default (either no selector
            given or unmatched hint fallback).
        stale_address_id: ``True`` when explicit ``address_id`` matched no valid native-ID address.
        warning: Human-readable fallback, stale-ID, missing-address, or disambiguation message.
    """

    selected: DeliveryLocation | None = None
    ambiguous_candidates: list[DeliveryLocation] = Field(default_factory=list)
    used_default: bool = False
    stale_address_id: bool = False
    warning: str | None = None


class AddressFetchResult(BaseModel):
    """Canonical result returned by :func:`fetch_saved_addresses`.

    Attributes:
        tool_name: Name of the read-only MCP address tool invoked, or ``None`` if unavailable.
        locations: Deduplicated saved delivery addresses across all fetched pages.
        total_reported: Total count reported by the server's pagination metadata, if available.
        pages_fetched: Number of tool pages fetched.
    """

    tool_name: str | None = None
    locations: list[DeliveryLocation] = Field(default_factory=list)
    total_reported: int | None = None
    pages_fetched: int = 0


def extract_building_or_society(formatted_address: str) -> str | None:
    """Deterministically extract a concise building, apartment, or society name.

    Parses comma-separated segments from Swiggy's ``addressLine`` or Zomato's
    ``location_name``, skips leading flat/house/floor/wing unit prefixes and
    trailing PIN/state/country tokens, prioritizes segments containing common
    residential/commercial building keywords, and falls back to the first
    descriptive non-unit segment.

    Args:
        formatted_address: Full formatted street address string.

    Returns:
        Concise building/society name (capped at ``MAX_BUILDING_NAME_LEN`` chars),
        or ``None`` if no descriptive segment can be extracted.
    """
    if not formatted_address or not formatted_address.strip():
        return None

    raw_segments = [seg.strip() for seg in formatted_address.split(",") if seg.strip()]
    if not raw_segments:
        return None

    candidates: list[str] = []
    for seg in raw_segments:
        cleaned = _PIN_CODE_RE.sub("", seg).strip(" -")
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered in _TAIL_GEO_TOKENS:
            continue
        if _UNIT_PREFIX_RE.match(cleaned):
            continue
        candidates.append(cleaned)

    if not candidates:
        return None

    chosen = next(
        (seg for seg in candidates if _BUILDING_KEYWORD_RE.search(seg)),
        candidates[0],
    )
    if len(chosen) > MAX_BUILDING_NAME_LEN:
        return chosen[: MAX_BUILDING_NAME_LEN - 1].rstrip() + "…"
    return chosen


def _make_missing_native_id_placeholder(
    platform: Platform,
    label: str,
    formatted_address: str,
) -> str:
    """Create a deterministic, non-positional placeholder ID when a payload omits native ID.

    Args:
        platform: Platform owning the address record.
        label: Address label.
        formatted_address: Full street address string.

    Returns:
        Deterministic placeholder identifier (never list-order dependent).
    """
    raw = f"{platform.value}|{label.strip().lower()}|{formatted_address.strip().lower()}".encode()
    digest = hashlib.blake2s(raw, digest_size=6).hexdigest()
    return f"missing-{digest}"


def _extract_distinguishing_segment(loc: DeliveryLocation) -> str | None:
    """Extract a leading unit/street segment distinct from ``building_or_society``.

    Args:
        loc: Saved delivery location.

    Returns:
        Leading distinguishing segment, or ``None`` if none is available.
    """
    if not loc.formatted_address.strip():
        return None
    segments = [seg.strip() for seg in loc.formatted_address.split(",") if seg.strip()]
    if not segments:
        return None
    first = segments[0]
    if loc.building_or_society and first.lower() == loc.building_or_society.lower():
        return None
    return first


def _finalize_platform_locations(
    locations: list[DeliveryLocation],
    *,
    has_explicit_default: bool,
) -> list[DeliveryLocation]:
    """Apply default fallback, badge collision widening, and unique ``display_name`` pass.

    All transformations are deterministic and invariant to list ordering.

    Args:
        locations: Parsed ``DeliveryLocation`` objects for a single platform.
        has_explicit_default: Whether the platform payload explicitly marked a default address.

    Returns:
        Finalized list of ``DeliveryLocation`` objects with unique badges and display names.
    """
    if not locations:
        return locations

    result = list(locations)
    if not has_explicit_default:
        default_idx = next((i for i, loc in enumerate(result) if loc.has_native_id), 0)
        result[default_idx] = result[default_idx].model_copy(update={"is_default": True})

    # 1. Order-independent badge collision widening to 4-char hash
    badge_groups: dict[str, list[int]] = {}
    for idx, loc in enumerate(result):
        badge_groups.setdefault(loc.badge, []).append(idx)

    for indices in badge_groups.values():
        if len(indices) >= 2:
            for idx in indices:
                loc = result[idx]
                widened = compute_address_badge(
                    loc.platform,
                    loc.address_id,
                    loc.building_or_society,
                    loc.label,
                    hash_len=4,
                )
                result[idx] = loc.model_copy(update={"badge": widened})

    # 2. Order-independent platform-unique display_name disambiguation
    name_groups: dict[str, list[int]] = {}
    for idx, loc in enumerate(result):
        name_groups.setdefault(loc.display_name.lower(), []).append(idx)

    for indices in name_groups.values():
        if len(indices) < 2:
            continue
        segments = {idx: _extract_distinguishing_segment(result[idx]) for idx in indices}
        non_empty_segs = [seg.lower() for seg in segments.values() if seg]
        all_distinct_segs = len(non_empty_segs) == len(indices) and len(set(non_empty_segs)) == len(
            indices
        )
        for idx in indices:
            loc = result[idx]
            if all_distinct_segs and segments[idx]:
                disambiguated = f"{loc.display_name} ({segments[idx]})"
            else:
                disambiguated = f"{loc.display_name} ({loc.badge})"
            result[idx] = loc.model_copy(update={"display_name": disambiguated})

    return result


def resolve_delivery_location(
    locations: list[DeliveryLocation],
    *,
    address_id: str | None = None,
    address_hint: str | None = None,
) -> AddressSelectionResult:
    """Resolve a target delivery location with strict precedence and zero silent stale-ID fallbacks.

    Resolution rules:
    1. Empty list -> ``selected=None`` with warning.
    2. Explicit ``address_id`` (native ID or short badge, requiring ``has_native_id=True``):
       exact match returns ``used_default=False``; no match returns ``stale_address_id=True``
       without falling back to default or ``address_hint``.
    3. Free-text ``address_hint`` evaluated in 5 deterministic tiers:
       (1) exact badge or address_id, (2) exact display_name or building_or_society,
       (3) substring building_or_society, (4) exact label,
       (5) substring label, display_name, or formatted_address.
       2+ matches at the winning tier returns ``ambiguous_candidates``; 0 matches falls
       back to platform default with ``used_default=True`` and a surfaced warning.
    4. Neither provided -> platform default with ``used_default=True``.

    Args:
        locations: Saved delivery addresses retrieved from a platform.
        address_id: Optional explicit native address ID or short badge.
        address_hint: Optional free-text label, building/society name, street substring, or badge.

    Returns:
        ``AddressSelectionResult`` describing the resolved location, ambiguity, stale ID, or fallback.
    """
    if not locations:
        return AddressSelectionResult(
            selected=None,
            warning="No saved delivery addresses found. Please add a delivery address in the app first.",
        )

    valid_locations = [loc for loc in locations if loc.has_native_id]
    platform_label = "Swiggy Food" if locations[0].platform is Platform.SWIGGY else "Zomato"

    if address_id and address_id.strip():
        cleaned_id = address_id.strip()
        cleaned_lower = cleaned_id.lower()
        exact_match = next(
            (
                loc
                for loc in valid_locations
                if loc.address_id.strip() == cleaned_id or loc.badge.lower() == cleaned_lower
            ),
            None,
        )
        if exact_match is not None:
            return AddressSelectionResult(selected=exact_match, used_default=False)
        return AddressSelectionResult(
            selected=None,
            used_default=False,
            stale_address_id=True,
            warning=f"Saved {platform_label} address '{cleaned_id}' no longer exists — please reselect.",
        )

    if not address_hint or not address_hint.strip():
        if not valid_locations:
            return AddressSelectionResult(
                selected=None,
                warning=f"No saved {platform_label} addresses with a valid native ID were found.",
            )
        default_loc = next((loc for loc in valid_locations if loc.is_default), valid_locations[0])
        return AddressSelectionResult(selected=default_loc, used_default=True)

    cleaned_hint = address_hint.strip()
    needle = cleaned_hint.lower()

    tiers: list[list[DeliveryLocation]] = [
        [
            loc
            for loc in locations
            if loc.badge.strip().lower() == needle or loc.address_id.strip().lower() == needle
        ],
        [
            loc
            for loc in locations
            if loc.display_name.strip().lower() == needle
            or (loc.building_or_society or "").strip().lower() == needle
        ],
        [
            loc
            for loc in locations
            if loc.building_or_society and needle in loc.building_or_society.strip().lower()
        ],
        [loc for loc in locations if loc.label.strip().lower() == needle],
        [
            loc
            for loc in locations
            if needle in loc.label.strip().lower()
            or needle in loc.display_name.strip().lower()
            or needle in loc.formatted_address.lower()
        ],
    ]

    for matches in tiers:
        if len(matches) == 1:
            chosen = matches[0]
            if not chosen.has_native_id:
                return AddressSelectionResult(
                    selected=None,
                    warning=(
                        f"Matched {platform_label} address '{chosen.display_name}' lacks a valid "
                        "native platform ID and cannot be used for delivery lookup."
                    ),
                )
            return AddressSelectionResult(selected=chosen, used_default=False)
        if len(matches) >= 2:
            choices = ", ".join(f"{loc.badge}: {loc.display_name}" for loc in matches)
            return AddressSelectionResult(
                selected=None,
                ambiguous_candidates=matches,
                warning=(
                    f"Multiple saved addresses match '{cleaned_hint}': {choices}. "
                    "Please specify a badge, building/society name, or address ID."
                ),
            )

    if not valid_locations:
        return AddressSelectionResult(
            selected=None,
            warning=f"No saved {platform_label} addresses with a valid native ID were found.",
        )

    default_loc = next((loc for loc in valid_locations if loc.is_default), valid_locations[0])
    return AddressSelectionResult(
        selected=default_loc,
        used_default=True,
        warning=(
            f"Address '{cleaned_hint}' not found; fell back to "
            f"'{default_loc.display_name}' ({default_loc.badge})."
        ),
    )


def _first_non_empty_str(mapping: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    """Return the first non-empty stripped string value for the given keys.

    Args:
        mapping: Source dictionary.
        keys: Ordered candidate keys to inspect.

    Returns:
        First non-empty stripped string, or ``None``.
    """
    for key in keys:
        val = mapping.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _extract_payload(result: Any) -> tuple[Any | None, str]:
    """Extract structured payload or raw text from an MCP ``CallToolResult``.

    Precedence:
    1. ``result.structuredContent`` when it is a ``dict`` or ``list``.
    2. JSON parsed from concatenated ``TextContent`` blocks in ``result.content``.
    3. Raw concatenated text for plain-text fallback parsing.

    Args:
        result: Raw ``CallToolResult`` returned by ``ClientSession.call_tool``.

    Returns:
        Tuple of ``(structured_payload_or_none, combined_text)``.
    """
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, (dict, list)):
        return structured, ""

    content = getattr(result, "content", None) or []
    texts: list[str] = []
    for block in content:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            texts.append(text)

    combined = "\n".join(texts)
    if not combined:
        return None, ""

    try:
        parsed = json.loads(combined)
    except json.JSONDecodeError:
        return None, combined
    return parsed, combined


def _unwrap_envelope(
    payload: Any,
) -> tuple[list[Any], dict[str, Any] | None, int | None, str | None]:
    """Unwrap address list, pagination metadata, total count, and default address ID.

    Args:
        payload: Parsed JSON/dict/list payload from an MCP address tool.

    Returns:
        Tuple of ``(raw_items, pagination_dict, total_reported, default_address_id)``.
    """
    if isinstance(payload, list):
        return payload, None, None, None
    if not isinstance(payload, dict):
        return [], None, None, None

    raw_items: list[Any] = []
    container: dict[str, Any] = payload

    for key in _ENVELOPE_KEYS:
        val = payload.get(key)
        if isinstance(val, list):
            raw_items = val
            break
        if isinstance(val, dict):
            for nested_key in _NESTED_LIST_KEYS:
                nested = val.get(nested_key)
                if isinstance(nested, list):
                    raw_items = nested
                    container = val
                    break
            if raw_items:
                break

    pagination = container.get("pagination") or payload.get("pagination")
    pagination_dict = pagination if isinstance(pagination, dict) else None

    total_reported: int | None = None
    for candidate in (
        pagination_dict.get("total") if pagination_dict else None,
        container.get("total"),
        payload.get("total"),
    ):
        if isinstance(candidate, int) and not isinstance(candidate, bool):
            total_reported = candidate
            break

    resolution = container.get("resolution") or payload.get("resolution")
    default_address_id: str | None = None
    if isinstance(resolution, dict):
        raw_default = resolution.get("defaultAddressId") or resolution.get("default_address_id")
        if isinstance(raw_default, str) and raw_default.strip():
            default_address_id = raw_default.strip()

    return raw_items, pagination_dict, total_reported, default_address_id


def _parse_plain_text_locations(platform: Platform, text: str) -> list[DeliveryLocation]:
    """Parse numbered plain-text address lines as a fallback when no JSON/structured data exists.

    Args:
        platform: Platform owning the addresses.
        text: Raw plain-text tool output.

    Returns:
        List of parsed ``DeliveryLocation`` objects (empty if no numbered lines match).
    """
    locations: list[DeliveryLocation] = []
    for line in text.splitlines():
        match = _NUMBERED_LINE_RE.match(line)
        if not match:
            continue
        idx = len(locations)
        category = (match.group("category") or "").strip()
        body = (match.group("body") or "").strip()
        raw_addr_id = (match.group("addr_id") or "").strip()
        label = category or f"Address {idx + 1}"
        has_native_id = bool(raw_addr_id)
        addr_id = (
            raw_addr_id
            if has_native_id
            else _make_missing_native_id_placeholder(platform, label, body)
        )
        locations.append(
            DeliveryLocation(
                platform=platform,
                address_id=addr_id,
                label=label,
                formatted_address=body,
                building_or_society=extract_building_or_society(body),
                has_native_id=has_native_id,
                is_default=False,
            )
        )
    return locations


def _parse_page_result(
    platform: Platform,
    result: Any,
    *,
    index_offset: int,
) -> tuple[list[DeliveryLocation], dict[str, Any] | None, int | None, bool]:
    """Parse a single MCP address-tool response page.

    Args:
        platform: Platform owning the addresses.
        result: Raw ``CallToolResult`` from the MCP server.
        index_offset: Starting index used for synthetic fallback IDs/labels.

    Returns:
        Tuple of ``(locations, pagination_dict, total_reported, has_explicit_default)``.
    """
    payload, raw_text = _extract_payload(result)
    if payload is None:
        fallback_locs = _parse_plain_text_locations(platform, raw_text)
        return fallback_locs, None, None, False

    raw_items, pagination_dict, total_reported, default_address_id = _unwrap_envelope(payload)
    locations: list[DeliveryLocation] = []
    has_explicit_default = False

    for offset, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue
        idx = index_offset + offset
        raw_id = item.get("id") or item.get("address_id") or item.get("addressId")
        label = _first_non_empty_str(item, _LABEL_KEYS) or f"Address {idx + 1}"
        formatted = _first_non_empty_str(item, _ADDRESS_TEXT_KEYS) or ""
        has_native_id = raw_id is not None and bool(str(raw_id).strip())
        addr_id = (
            str(raw_id).strip()
            if has_native_id
            else _make_missing_native_id_placeholder(platform, label, formatted)
        )

        if default_address_id is not None:
            is_default = has_native_id and addr_id == default_address_id
        else:
            is_default = bool(item.get("is_default") or item.get("default"))

        if is_default:
            has_explicit_default = True

        locations.append(
            DeliveryLocation(
                platform=platform,
                address_id=addr_id,
                label=label,
                formatted_address=formatted,
                building_or_society=extract_building_or_society(formatted),
                has_native_id=has_native_id,
                is_default=is_default,
            )
        )

    return locations, pagination_dict, total_reported, has_explicit_default


def parse_locations_from_tool_result(
    platform: Platform,
    result: Any,
) -> list[DeliveryLocation]:
    """Parse ``DeliveryLocation`` objects from a single MCP address-list tool response.

    Args:
        platform: Platform owning the addresses.
        result: Raw ``CallToolResult`` from the MCP server.

    Returns:
        List of parsed ``DeliveryLocation`` records with unique badges and display names.
    """
    locations, _, _, has_explicit_default = _parse_page_result(platform, result, index_offset=0)
    return _finalize_platform_locations(locations, has_explicit_default=has_explicit_default)


def _has_more_pages(pagination: dict[str, Any] | None, current_page: int) -> bool:
    """Determine whether the MCP address tool has additional pages to fetch.

    Args:
        pagination: Optional ``pagination`` dictionary from the tool response.
        current_page: 1-based page number just fetched.

    Returns:
        ``True`` if another page should be requested.
    """
    if not isinstance(pagination, dict):
        return False
    has_more = pagination.get("hasMore")
    if isinstance(has_more, bool):
        return has_more
    total_pages = pagination.get("totalPages")
    if isinstance(total_pages, int) and not isinstance(total_pages, bool):
        return current_page < total_pages
    return False


def _tool_supports_pagination(tool: Any) -> bool:
    """Check whether an MCP tool's input schema accepts a ``page`` parameter.

    Args:
        tool: MCP ``Tool`` metadata object returned by ``session.list_tools()``.

    Returns:
        ``True`` if ``inputSchema.properties`` defines ``page``.
    """
    schema = getattr(tool, "inputSchema", None)
    if not isinstance(schema, dict):
        return False
    props = schema.get("properties")
    return isinstance(props, dict) and "page" in props


async def fetch_saved_addresses(
    platform: Platform,
    session: ClientSession,
    *,
    max_pages: int = MAX_ADDRESS_PAGES,
) -> AddressFetchResult:
    """Fetch all saved delivery addresses from an active MCP session, following pagination.

    Args:
        platform: Target platform.
        session: Initialized MCP ``ClientSession``.
        max_pages: Defensive upper bound on pages fetched (defaults to ``MAX_ADDRESS_PAGES``).

    Returns:
        ``AddressFetchResult`` with deduplicated ``DeliveryLocation`` records in rank order.
    """
    tools_response = await session.list_tools()
    allowed_address_tools = [
        tool
        for tool in tools_response.tools
        if is_tool_allowed(platform, tool.name) and "address" in tool.name.lower()
    ]
    if not allowed_address_tools:
        return AddressFetchResult()

    selected = next(
        (t for t in allowed_address_tools if "get" in t.name.lower() or "list" in t.name.lower()),
        allowed_address_tools[0],
    )
    supports_page = _tool_supports_pagination(selected)

    all_locations: list[DeliveryLocation] = []
    seen_ids: set[str] = set()
    total_reported: int | None = None
    any_explicit_default = False
    pages_fetched = 0

    first_result = await session.call_tool(selected.name, arguments={})
    pages_fetched = 1
    if getattr(first_result, "isError", False):
        return AddressFetchResult(tool_name=selected.name, pages_fetched=pages_fetched)

    page_locs, pagination, page_total, page_has_default = _parse_page_result(
        platform, first_result, index_offset=0
    )
    total_reported = page_total
    any_explicit_default = any_explicit_default or page_has_default
    for loc in page_locs:
        if loc.address_id not in seen_ids:
            seen_ids.add(loc.address_id)
            all_locations.append(loc)

    while (
        supports_page and pages_fetched < max_pages and _has_more_pages(pagination, pages_fetched)
    ):
        next_page = pages_fetched + 1
        next_result = await session.call_tool(selected.name, arguments={"page": next_page})
        pages_fetched += 1
        if getattr(next_result, "isError", False):
            break

        next_locs, pagination, next_total, next_has_default = _parse_page_result(
            platform, next_result, index_offset=len(all_locations)
        )
        if total_reported is None and next_total is not None:
            total_reported = next_total
        any_explicit_default = any_explicit_default or next_has_default

        added = 0
        for loc in next_locs:
            if loc.address_id not in seen_ids:
                seen_ids.add(loc.address_id)
                all_locations.append(loc)
                added += 1
        if added == 0:
            break

    finalized = _finalize_platform_locations(
        all_locations,
        has_explicit_default=any_explicit_default,
    )

    return AddressFetchResult(
        tool_name=selected.name,
        locations=finalized,
        total_reported=total_reported,
        pages_fetched=pages_fetched,
    )
