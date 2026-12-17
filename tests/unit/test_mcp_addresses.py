"""Unit tests for shared MCP saved-address retrieval and parsing."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, cast

from mcp import ClientSession

from bhookh.auth.models import DeliveryLocation, Platform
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
    ambig = resolve_delivery_location(locations, "Friends and Family")
    assert ambig.selected is None
    assert [c.address_id for c in ambig.ambiguous_candidates] == ["addr-1", "addr-2"]
    assert ambig.warning is not None
    assert "Friends and Family — Lodha Belmondo" in ambig.warning
    assert "Friends and Family — Prestige Shantiniketan" in ambig.warning

    # Exact building/society name resolves unambiguously
    by_building = resolve_delivery_location(locations, "Lodha Belmondo")
    assert by_building.selected is not None
    assert by_building.selected.address_id == "addr-1"
    assert by_building.ambiguous_candidates == []

    # Substring building/society resolves unambiguously
    by_sub = resolve_delivery_location(locations, "Shantiniketan")
    assert by_sub.selected is not None
    assert by_sub.selected.address_id == "addr-2"

    # Exact address_id takes highest precedence
    by_id = resolve_delivery_location(locations, "addr-3")
    assert by_id.selected is not None
    assert by_id.selected.address_id == "addr-3"

    # Unmatched hint falls back to default with warning
    fallback = resolve_delivery_location(locations, "Nonexistent Villa")
    assert fallback.selected is not None
    assert fallback.selected.address_id == "addr-1"
    assert fallback.warning is not None
    assert "fell back" in fallback.warning

    # Empty address list returns None with prompt warning
    empty = resolve_delivery_location([], "Home")
    assert empty.selected is None
    assert empty.warning is not None
