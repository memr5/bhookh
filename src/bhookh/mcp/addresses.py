"""Shared saved-address retrieval and parsing for Swiggy Food and Zomato MCP servers."""

from __future__ import annotations

import json
import re
from typing import Any

from mcp import ClientSession
from pydantic import BaseModel, Field

from bhookh.auth.models import Platform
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
        selected: Unambiguously resolved delivery address, or ``None`` if missing or ambiguous.
        ambiguous_candidates: Matching candidate addresses when ``address_hint`` matched 2+ entries.
        warning: Human-readable fallback, missing-address, or disambiguation message.
    """

    selected: DeliveryLocation | None = None
    ambiguous_candidates: list[DeliveryLocation] = Field(default_factory=list)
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


def resolve_delivery_location(
    locations: list[DeliveryLocation],
    address_hint: str | None = None,
) -> AddressSelectionResult:
    """Resolve a target delivery location with ambiguity detection.

    Precedence when ``address_hint`` is provided:
    1. Exact ``address_id`` match.
    2. Exact ``display_name`` or exact ``building_or_society`` match.
    3. Substring ``building_or_society`` match.
    4. Exact ``label`` match.
    5. Substring ``label``, ``display_name``, or ``formatted_address`` match.

    Whenever an explicit ``address_hint`` matches 2 or more distinct saved
    addresses at the winning tier, returns ``selected=None`` with
    ``ambiguous_candidates`` populated instead of silently picking the first one.

    Args:
        locations: Saved delivery addresses retrieved from a platform.
        address_hint: Optional label, building/society name, street substring, or ID.

    Returns:
        ``AddressSelectionResult`` describing the selected address, ambiguity, or fallback.
    """
    if not locations:
        return AddressSelectionResult(
            selected=None,
            warning="No saved delivery addresses found. Please add a delivery address in the app first.",
        )

    if not address_hint or not address_hint.strip():
        default_loc = next((loc for loc in locations if loc.is_default), locations[0])
        return AddressSelectionResult(selected=default_loc)

    cleaned_hint = address_hint.strip()
    needle = cleaned_hint.lower()

    tiers: list[list[DeliveryLocation]] = [
        [loc for loc in locations if loc.address_id.strip().lower() == needle],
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
            return AddressSelectionResult(selected=matches[0])
        if len(matches) >= 2:
            choices = ", ".join(loc.display_name for loc in matches)
            return AddressSelectionResult(
                selected=None,
                ambiguous_candidates=matches,
                warning=(
                    f"Multiple saved addresses match '{cleaned_hint}': {choices}. "
                    "Please specify the building/society name or address ID."
                ),
            )

    default_loc = next((loc for loc in locations if loc.is_default), locations[0])
    return AddressSelectionResult(
        selected=default_loc,
        warning=f"Address '{cleaned_hint}' not found; fell back to '{default_loc.display_name}'.",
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
        addr_id = (match.group("addr_id") or "").strip() or f"{platform.value}-{idx}"
        label = category or f"Address {idx + 1}"
        locations.append(
            DeliveryLocation(
                platform=platform,
                address_id=addr_id,
                label=label,
                formatted_address=body,
                building_or_society=extract_building_or_society(body),
                is_default=idx == 0,
            )
        )
    return locations


def _parse_page_result(
    platform: Platform,
    result: Any,
    *,
    index_offset: int = 0,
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
        return fallback_locs, None, None, bool(fallback_locs)

    raw_items, pagination_dict, total_reported, default_address_id = _unwrap_envelope(payload)
    locations: list[DeliveryLocation] = []
    has_explicit_default = False

    for offset, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue
        idx = index_offset + offset
        raw_id = item.get("id") or item.get("address_id") or item.get("addressId")
        addr_id = (
            str(raw_id).strip()
            if raw_id is not None and str(raw_id).strip()
            else f"{platform.value}-{idx}"
        )
        label = _first_non_empty_str(item, _LABEL_KEYS) or f"Address {idx + 1}"
        formatted = _first_non_empty_str(item, _ADDRESS_TEXT_KEYS) or ""

        if default_address_id is not None:
            is_default = addr_id == default_address_id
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
        List of parsed ``DeliveryLocation`` records.
    """
    locations, _, _, has_explicit_default = _parse_page_result(platform, result)
    if locations and not has_explicit_default:
        locations[0] = locations[0].model_copy(update={"is_default": True})
    return locations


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

    if all_locations and not any_explicit_default:
        all_locations[0] = all_locations[0].model_copy(update={"is_default": True})

    return AddressFetchResult(
        tool_name=selected.name,
        locations=all_locations,
        total_reported=total_reported,
        pages_fetched=pages_fetched,
    )
