"""Unit tests for shared MCP saved-address retrieval and parsing."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, cast

from mcp import ClientSession

from bhookh.auth.models import DeliveryLocation, Platform, compute_address_badge
from bhookh.mcp.addresses import (
    extract_building_or_society,
    fetch_saved_addresses,
    parse_locations_from_tool_result,
    resolve_delivery_location,
)


@dataclass
class _FakeTextBlock:
    """Minimal stand-in for ``mcp.types.TextContent``."""

    text: str


@dataclass
class _FakeCallToolResult:
    """Minimal stand-in for ``mcp.types.CallToolResult``."""

    content: list[_FakeTextBlock] = field(default_factory=list)
    structuredContent: dict[str, Any] | list[Any] | None = None
    isError: bool = False


@dataclass
class _FakeTool:
    """Minimal stand-in for ``mcp.types.Tool``."""

    name: str
    inputSchema: dict[str, Any] = field(default_factory=dict)


@dataclass
class _FakeListToolsResult:
    """Minimal stand-in for ``mcp.types.ListToolsResult``."""

    tools: list[_FakeTool]


class _FakeSession:
    """Stub MCP ``ClientSession`` recording calls and returning scripted tool results."""

    def __init__(
        self,
        tools: list[_FakeTool],
        handler: Any,
    ) -> None:
        """Initialize fake session.

        Args:
            tools: Tools advertised by ``list_tools``.
            handler: Callable ``(name, arguments) -> _FakeCallToolResult``.
        """
        self._tools = tools
        self._handler = handler
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self) -> _FakeListToolsResult:
        """Return scripted tool list.

        Returns:
            ``_FakeListToolsResult`` with configured tools.
        """
        return _FakeListToolsResult(tools=self._tools)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> _FakeCallToolResult:
        """Record tool invocation and return scripted response.

        Args:
            name: MCP tool name.
            arguments: Tool call arguments.

        Returns:
            Scripted ``_FakeCallToolResult``.
        """
        self.calls.append((name, dict(arguments)))
        return self._handler(name, arguments)


def test_parse_swiggy_structured_content_with_plain_text_block() -> None:
    """Swiggy ``structuredContent`` parses all addresses even when text block is plain text."""
    result = _FakeCallToolResult(
        content=[
            _FakeTextBlock(
                text=(
                    "Found 3 saved addresses (page 1 of 1, showing 3):\n"
                    "1. [Home] Flat 404 (ID: sw-1)\n"
                    "2. [Work] Tech Park (ID: sw-2)\n"
                    "3. [Friends and Family] Parents House (ID: sw-3)"
                )
            )
        ],
        structuredContent={
            "addresses": [
                {
                    "id": "sw-1",
                    "addressLine": "Flat 404, Baner, Pune",
                    "addressCategory": "HOME",
                    "addressTag": "My Home",
                },
                {
                    "id": "sw-2",
                    "addressLine": "Tower B, Tech Park, Pune",
                    "addressCategory": "WORK",
                    "addressTag": "",
                },
                {
                    "id": "sw-3",
                    "addressLine": "12 MG Road, Pune",
                    "addressCategory": "FRIENDS_AND_FAMILY",
                    "addressTag": "Parents",
                },
            ],
            "total": 3,
            "pagination": {
                "page": 1,
                "pageSize": 10,
                "total": 3,
                "totalPages": 1,
                "hasMore": False,
            },
            "resolution": {
                "defaultAddressId": "sw-2",
            },
        },
    )

    locations = parse_locations_from_tool_result(Platform.SWIGGY, result)
    assert len(locations) == 3
    assert [loc.address_id for loc in locations] == ["sw-1", "sw-2", "sw-3"]
    assert [loc.label for loc in locations] == ["My Home", "WORK", "Parents"]
    assert locations[0].formatted_address == "Flat 404, Baner, Pune"
    assert [loc.is_default for loc in locations] == [False, True, False]


def test_parse_zomato_structured_content_result_envelope() -> None:
    """Zomato ``result.addresses`` envelope and ``location_name`` parse accurately."""
    result = _FakeCallToolResult(
        structuredContent={
            "result": {
                "addresses": [
                    {
                        "address_id": "zm-101",
                        "location_name": "Koramangala 5th Block, Bengaluru",
                        "label": "Home",
                    },
                    {
                        "address_id": "zm-102",
                        "location_name": "Outer Ring Road, Bengaluru",
                        "label": "Office",
                    },
                ],
                "success": True,
                "message": None,
            }
        }
    )

    locations = parse_locations_from_tool_result(Platform.ZOMATO, result)
    assert len(locations) == 2
    assert locations[0].address_id == "zm-101"
    assert locations[0].label == "Home"
    assert locations[0].formatted_address == "Koramangala 5th Block, Bengaluru"
    assert locations[0].is_default is True
    assert locations[1].address_id == "zm-102"
    assert locations[1].label == "Office"
    assert locations[1].is_default is False


def test_parse_legacy_json_text_content_without_structured_content() -> None:
    """Fallback to JSON parsing in ``TextContent`` works when ``structuredContent`` is absent."""
    payload = {
        "addresses": [
            {"id": "a1", "label": "Home", "address": "Indiranagar"},
            {"id": "a2", "label": "Work", "address": "HSR Layout", "is_default": True},
        ]
    }
    result = _FakeCallToolResult(content=[_FakeTextBlock(text=json.dumps(payload))])

    locations = parse_locations_from_tool_result(Platform.SWIGGY, result)
    assert len(locations) == 2
    assert [loc.label for loc in locations] == ["Home", "Work"]
    assert [loc.is_default for loc in locations] == [False, True]


def test_parse_plain_text_numbered_list_fallback() -> None:
    """Plain-text numbered list parses every entry instead of collapsing to count 1."""
    result = _FakeCallToolResult(
        content=[
            _FakeTextBlock(
                text=(
                    "Found 2 saved addresses (page 1 of 1, showing 2):\n"
                    "1. [Home] Flat 404, Pune (ID: id-1)\n"
                    "2. [Work] Tower B, Pune (ID: id-2)"
                )
            )
        ]
    )

    locations = parse_locations_from_tool_result(Platform.SWIGGY, result)
    assert len(locations) == 2
    assert [loc.address_id for loc in locations] == ["id-1", "id-2"]
    assert [loc.label for loc in locations] == ["Home", "Work"]
    assert locations[0].formatted_address == "Flat 404, Pune"


def test_parse_unstructured_non_address_text_returns_empty() -> None:
    """Non-JSON text without numbered address lines returns an empty list rather than 1."""
    result = _FakeCallToolResult(content=[_FakeTextBlock(text="No saved addresses available.")])
    assert parse_locations_from_tool_result(Platform.SWIGGY, result) == []


async def test_fetch_saved_addresses_follows_swiggy_pagination_and_deduplicates() -> None:
    """Swiggy pagination loops while ``hasMore`` is true and deduplicates overlapping IDs."""
    tools = [
        _FakeTool(name="create_address"),
        _FakeTool(name="delete_address"),
        _FakeTool(
            name="get_addresses",
            inputSchema={"type": "object", "properties": {"page": {"type": "number"}}},
        ),
    ]

    def _handler(_name: str, arguments: dict[str, Any]) -> _FakeCallToolResult:
        page = int(arguments.get("page", 1))
        if page == 1:
            return _FakeCallToolResult(
                structuredContent={
                    "addresses": [
                        {"id": "sw-1", "addressTag": "Home", "addressLine": "Addr 1"},
                        {"id": "sw-2", "addressTag": "Work", "addressLine": "Addr 2"},
                    ],
                    "pagination": {
                        "page": 1,
                        "pageSize": 2,
                        "total": 3,
                        "totalPages": 2,
                        "hasMore": True,
                    },
                    "resolution": {"defaultAddressId": "sw-2"},
                }
            )
        return _FakeCallToolResult(
            structuredContent={
                "addresses": [
                    {"id": "sw-2", "addressTag": "Work", "addressLine": "Addr 2"},
                    {"id": "sw-3", "addressTag": "Gym", "addressLine": "Addr 3"},
                ],
                "pagination": {
                    "page": 2,
                    "pageSize": 2,
                    "total": 3,
                    "totalPages": 2,
                    "hasMore": False,
                },
            }
        )

    session = _FakeSession(tools=tools, handler=_handler)
    fetch_res = await fetch_saved_addresses(Platform.SWIGGY, cast(ClientSession, session))

    assert fetch_res.tool_name == "get_addresses"
    assert fetch_res.pages_fetched == 2
    assert fetch_res.total_reported == 3
    assert [loc.address_id for loc in fetch_res.locations] == ["sw-1", "sw-2", "sw-3"]
    assert [loc.label for loc in fetch_res.locations] == ["Home", "Work", "Gym"]
    assert [loc.is_default for loc in fetch_res.locations] == [False, True, False]
    assert session.calls == [("get_addresses", {}), ("get_addresses", {"page": 2})]


def test_extract_building_or_society_indian_address_formats() -> None:
    """Deterministic extractor handles flat prefixes, keywords, PIN/state tails, and caps."""
    assert (
        extract_building_or_society(
            "Flat 404, B Wing, Prestige Shantiniketan, Whitefield, Bengaluru, Karnataka 560048, India"
        )
        == "Prestige Shantiniketan"
    )
    assert (
        extract_building_or_society(
            "404, 4th Floor, Koramangala, Prestige Acropolis Apartments, Bengaluru 560029"
        )
        == "Prestige Acropolis Apartments"
    )
    assert (
        extract_building_or_society("Tower B, Embassy Tech Park, Outer Ring Road, Bengaluru")
        == "Embassy Tech Park"
    )
    assert extract_building_or_society("Flat 12, 560048, Karnataka, India") is None
    assert extract_building_or_society("") is None

    long_name = "A" * 60 + " Apartments, Bengaluru"
    extracted = extract_building_or_society(long_name)
    assert extracted is not None
    assert len(extracted) <= 48
    assert extracted.endswith("…")


def test_parse_populates_building_and_disambiguated_display_name() -> None:
    """Parsed Swiggy and Zomato locations populate ``building_or_society`` and ``display_name``."""
    result = _FakeCallToolResult(
        structuredContent={
            "addresses": [
                {
                    "id": "sw-1",
                    "addressLine": "Flat 1203, Lodha Belmondo, Gahunje, Pune, Maharashtra 412101",
                    "addressCategory": "Friends and Family",
                },
                {
                    "id": "sw-2",
                    "addressLine": "B-402, Prestige Shantiniketan, Whitefield, Bengaluru",
                    "addressCategory": "Friends and Family",
                },
            ]
        }
    )

    locations = parse_locations_from_tool_result(Platform.SWIGGY, result)
    assert [loc.building_or_society for loc in locations] == [
        "Lodha Belmondo",
        "Prestige Shantiniketan",
    ]
    assert [loc.display_name for loc in locations] == [
        "Friends and Family — Lodha Belmondo",
        "Friends and Family — Prestige Shantiniketan",
    ]


def test_resolve_delivery_location_precedence_and_ambiguity() -> None:
    """Selection matches ID, building/society, and label while flagging ambiguous labels."""
    loc_lodha = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="addr-1",
        label="Friends and Family",
        formatted_address="Flat 1203, Lodha Belmondo, Pune",
        building_or_society="Lodha Belmondo",
        is_default=True,
    )
    loc_prestige = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="addr-2",
        label="Friends and Family",
        formatted_address="B-402, Prestige Shantiniketan, Bengaluru",
        building_or_society="Prestige Shantiniketan",
        is_default=False,
    )
    loc_work = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="addr-3",
        label="Work",
        formatted_address="Tower C, Embassy TechVillage, Bengaluru",
        building_or_society="Embassy TechVillage",
        is_default=False,
    )
    locations = [loc_lodha, loc_prestige, loc_work]

    # Ambiguous generic label -> must NOT silently guess
    ambig = resolve_delivery_location(locations, address_hint="Friends and Family")
    assert ambig.selected is None
    assert ambig.used_default is False
    assert ambig.stale_address_id is False
    assert [c.address_id for c in ambig.ambiguous_candidates] == ["addr-1", "addr-2"]
    assert ambig.warning is not None
    assert "Friends and Family — Lodha Belmondo" in ambig.warning
    assert "Friends and Family — Prestige Shantiniketan" in ambig.warning
    assert loc_lodha.badge in ambig.warning
    assert loc_prestige.badge in ambig.warning

    # Exact building/society name resolves unambiguously
    by_building = resolve_delivery_location(locations, address_hint="Lodha Belmondo")
    assert by_building.selected is not None
    assert by_building.selected.address_id == "addr-1"
    assert by_building.used_default is False
    assert by_building.ambiguous_candidates == []

    # Substring building/society resolves unambiguously
    by_sub = resolve_delivery_location(locations, address_hint="Shantiniketan")
    assert by_sub.selected is not None
    assert by_sub.selected.address_id == "addr-2"
    assert by_sub.used_default is False

    # Exact address_id via hint takes tier-1 precedence
    by_id = resolve_delivery_location(locations, address_hint="addr-3")
    assert by_id.selected is not None
    assert by_id.selected.address_id == "addr-3"

    # Exact badge via hint takes tier-1 precedence (case-insensitive)
    by_badge = resolve_delivery_location(locations, address_hint=loc_prestige.badge.upper())
    assert by_badge.selected is not None
    assert by_badge.selected.address_id == "addr-2"
    assert by_badge.used_default is False

    # Unmatched hint falls back to default with warning including badge
    fallback = resolve_delivery_location(locations, address_hint="Nonexistent Villa")
    assert fallback.selected is not None
    assert fallback.selected.address_id == "addr-1"
    assert fallback.used_default is True
    assert fallback.warning is not None
    assert "fell back" in fallback.warning
    assert loc_lodha.badge in fallback.warning

    # Empty address list returns None with prompt warning
    empty = resolve_delivery_location([], address_hint="Home")
    assert empty.selected is None
    assert empty.warning is not None


def test_compute_address_badge_rules_and_determinism() -> None:
    """Badge generation follows Option C rules: slug, suffix drop, Crockford Base32, fallback."""
    crockford = set("0123456789abcdefghjkmnpqrstvwxyz")
    forbidden = set("ilou")

    # Standard building name picks longest non-stop-word token + 2-char Crockford hash
    b1 = compute_address_badge(
        Platform.SWIGGY, "sw-101", "Prestige Shantiniketan", "Friends and Family"
    )
    slug1, suffix1 = b1.rsplit("-", 1)
    assert slug1 == "shantiniketan"
    assert len(suffix1) == 2
    assert set(suffix1) <= crockford
    assert not (set(suffix1) & forbidden)
    # Deterministic
    assert b1 == compute_address_badge(
        Platform.SWIGGY, "sw-101", "Prestige Shantiniketan", "Friends and Family"
    )
    # Platform-scoped hash differs for Zomato with same address_id
    b1_zm = compute_address_badge(
        Platform.ZOMATO, "sw-101", "Prestige Shantiniketan", "Friends and Family"
    )
    assert b1_zm != b1

    # Generic suffixes dropped when descriptive tokens remain
    b_apt = compute_address_badge(
        Platform.SWIGGY, "sw-102", "Prestige Acropolis Apartments", "Home"
    )
    assert b_apt.startswith("acropolis-")

    # Ties in token length broken by last token
    b_tie = compute_address_badge(Platform.SWIGGY, "sw-103", "Alpha Bravo", "Home")
    assert b_tie.startswith("bravo-")

    # Slug capped at 14 chars
    b_long = compute_address_badge(Platform.SWIGGY, "sw-104", "Supercalifragilistic Tower", "Home")
    assert b_long.rsplit("-", 1)[0] == "supercalifragi"

    # Non-generic label fallback when building_or_society is None
    b_label = compute_address_badge(Platform.ZOMATO, "zm-201", None, "Parents")
    assert b_label.startswith("parents-")
    assert len(b_label.rsplit("-", 1)[1]) == 2

    # Generic/empty/numeric-only falls back to <sw|zm>-<4-char-hash>
    b_generic_sw = compute_address_badge(Platform.SWIGGY, "sw-999", None, "Friends and Family")
    assert b_generic_sw.startswith("sw-")
    assert len(b_generic_sw.rsplit("-", 1)[1]) == 4
    assert set(b_generic_sw.rsplit("-", 1)[1]) <= crockford

    b_generic_zm = compute_address_badge(Platform.ZOMATO, "zm-999", "12345", "Home")
    assert b_generic_zm.startswith("zm-")
    assert len(b_generic_zm.rsplit("-", 1)[1]) == 4
    assert set(b_generic_zm.rsplit("-", 1)[1]) <= crockford


def test_badge_collision_widens_to_4_chars_independently_of_order() -> None:
    """Two distinct addresses colliding on 2-char badge both widen to 4-char hash regardless of order."""
    # Find two native IDs on Platform.SWIGGY that share the same 2-char badge suffix
    seen: dict[str, str] = {}
    id_a = id_b = ""
    for i in range(5000):
        candidate_id = f"native-{i}"
        badge = compute_address_badge(Platform.SWIGGY, candidate_id, "Lodha Belmondo", "Home")
        if badge in seen:
            id_a = seen[badge]
            id_b = candidate_id
            break
        seen[badge] = candidate_id
    assert id_a
    assert id_b

    res_ab = _FakeCallToolResult(
        structuredContent={
            "addresses": [
                {"id": id_a, "addressTag": "Home", "addressLine": "Flat 101, Lodha Belmondo, Pune"},
                {"id": id_b, "addressTag": "Home", "addressLine": "Flat 202, Lodha Belmondo, Pune"},
            ]
        }
    )
    res_ba = _FakeCallToolResult(
        structuredContent={
            "addresses": [
                {"id": id_b, "addressTag": "Home", "addressLine": "Flat 202, Lodha Belmondo, Pune"},
                {"id": id_a, "addressTag": "Home", "addressLine": "Flat 101, Lodha Belmondo, Pune"},
            ]
        }
    )

    locs_ab = parse_locations_from_tool_result(Platform.SWIGGY, res_ab)
    locs_ba = parse_locations_from_tool_result(Platform.SWIGGY, res_ba)

    badges_ab = {loc.address_id: loc.badge for loc in locs_ab}
    badges_ba = {loc.address_id: loc.badge for loc in locs_ba}

    # Both colliding addresses widen to 4-char hash and stay distinct
    assert badges_ab[id_a] != badges_ab[id_b]
    assert len(badges_ab[id_a].rsplit("-", 1)[1]) == 4
    assert len(badges_ab[id_b].rsplit("-", 1)[1]) == 4
    # Completely order-independent
    assert badges_ab == badges_ba


def test_duplicate_label_and_building_disambiguates_display_names() -> None:
    """Addresses sharing both label and building receive unique display_names."""
    res_units = _FakeCallToolResult(
        structuredContent={
            "addresses": [
                {
                    "id": "sw-1",
                    "addressTag": "Friends and Family",
                    "addressLine": "Flat 404, Prestige Shantiniketan, Whitefield, Bengaluru",
                },
                {
                    "id": "sw-2",
                    "addressTag": "Friends and Family",
                    "addressLine": "Flat 505, Prestige Shantiniketan, Whitefield, Bengaluru",
                },
            ]
        }
    )
    locs_units = parse_locations_from_tool_result(Platform.SWIGGY, res_units)
    assert len({loc.display_name for loc in locs_units}) == 2

    # Identical formatted addresses fall back to badge disambiguation
    res_same_text = _FakeCallToolResult(
        structuredContent={
            "addresses": [
                {
                    "id": "sw-10",
                    "addressTag": "Home",
                    "addressLine": "Prestige Shantiniketan, Whitefield, Bengaluru",
                },
                {
                    "id": "sw-11",
                    "addressTag": "Home",
                    "addressLine": "Prestige Shantiniketan, Whitefield, Bengaluru",
                },
            ]
        }
    )
    locs_same = parse_locations_from_tool_result(Platform.SWIGGY, res_same_text)
    assert len({loc.display_name for loc in locs_same}) == 2
    assert locs_same[0].badge in locs_same[0].display_name
    assert locs_same[1].badge in locs_same[1].display_name


def test_missing_native_id_flagged_without_positional_id() -> None:
    """Missing native IDs set has_native_id=False and never fabricate positional IDs like swiggy-0."""
    res_json = _FakeCallToolResult(
        structuredContent={
            "addresses": [
                {"addressTag": "Home", "addressLine": "Flat 101, Lodha Belmondo, Pune"},
                {"id": "sw-real", "addressTag": "Work", "addressLine": "Embassy TechVillage, Pune"},
            ]
        }
    )
    locs = parse_locations_from_tool_result(Platform.SWIGGY, res_json)
    assert locs[0].has_native_id is False
    assert locs[0].address_id != "swiggy-0"
    assert not locs[0].address_id.startswith("swiggy-")
    assert locs[1].has_native_id is True
    assert locs[1].address_id == "sw-real"
    # Default prefers valid native-ID location
    assert locs[1].is_default is True

    # Plain-text fallback without (ID: ...) also flags has_native_id=False
    res_text = _FakeCallToolResult(content=[_FakeTextBlock(text="1. [Home] Flat 404, Pune")])
    text_locs = parse_locations_from_tool_result(Platform.ZOMATO, res_text)
    assert len(text_locs) == 1
    assert text_locs[0].has_native_id is False
    assert text_locs[0].address_id != "zomato-0"

    # Explicit ID lookup rejects non-native-ID records
    stale = resolve_delivery_location(locs, address_id=locs[0].address_id)
    assert stale.selected is None
    assert stale.stale_address_id is True


def test_resolve_delivery_location_explicit_id_and_stale_fail_fast() -> None:
    """Explicit address_id matches native ID or badge and fails fast without fallback when stale."""
    loc1 = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="native-100",
        label="Home",
        formatted_address="Flat 101, Lodha Belmondo, Pune",
        building_or_society="Lodha Belmondo",
        is_default=True,
    )
    loc2 = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="native-200",
        label="Work",
        formatted_address="Tower C, Embassy TechVillage, Bengaluru",
        building_or_society="Embassy TechVillage",
        is_default=False,
    )
    locs = [loc1, loc2]

    # Exact native ID
    by_native = resolve_delivery_location(locs, address_id="native-200", address_hint="Home")
    assert by_native.selected is not None
    assert by_native.selected.address_id == "native-200"
    assert by_native.used_default is False
    assert by_native.stale_address_id is False

    # Exact badge via explicit address_id
    by_badge = resolve_delivery_location(locs, address_id=loc2.badge.upper())
    assert by_badge.selected is not None
    assert by_badge.selected.address_id == "native-200"
    assert by_badge.used_default is False
    assert by_badge.stale_address_id is False

    # Stale explicit ID MUST NOT fall back to default or hint
    stale = resolve_delivery_location(locs, address_id="deleted-999", address_hint="Home")
    assert stale.selected is None
    assert stale.used_default is False
    assert stale.stale_address_id is True
    assert stale.warning is not None
    assert "Swiggy Food" in stale.warning
    assert "deleted-999" in stale.warning

    # No selector uses platform default with used_default=True
    default_res = resolve_delivery_location(locs)
    assert default_res.selected is not None
    assert default_res.selected.address_id == "native-100"
    assert default_res.used_default is True
    assert default_res.warning is None
