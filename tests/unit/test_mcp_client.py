"""Unit tests for MCP tool JSON Schema sanitization and Gemini tool binding compatibility."""

from __future__ import annotations

import logging
from copy import deepcopy
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.tools import StructuredTool
from langchain_google_genai._function_utils import convert_to_genai_function_declarations
from langchain_mcp_adapters.interceptors import MCPToolCallRequest
from mcp.types import CallToolResult, TextContent

from bhookh.auth.models import Platform
from bhookh.mcp.client import (
    load_filtered_platform_tools,
    sanitize_tool_json_schema,
    swiggy_structured_content_interceptor,
)


def _swiggy_search_menu_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "addressId": {"type": "string", "description": "Saved address ID"},
            "latitude": {"type": "number", "description": "Latitude"},
            "longitude": {"type": "number", "description": "Longitude"},
            "query": {"type": "string", "description": "Dish search query"},
            "vegFilter": {
                "type": "number",
                "description": "Veg filter flag (0 or 1)",
                "enum": [0, 1],
            },
            "sortBy": {
                "type": "string",
                "description": "Sort ordering",
                "enum": ["RELEVANCE", "DELIVERY_TIME", "RATING"],
            },
        },
        "required": ["query"],
        "anyOf": [
            {"required": ["addressId"]},
            {"required": ["latitude", "longitude"]},
        ],
    }


def _swiggy_search_restaurants_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "addressId": {"type": "string", "description": "Saved address ID"},
            "latitude": {"type": "number", "description": "Latitude"},
            "longitude": {"type": "number", "description": "Longitude"},
            "query": {"type": "string", "description": "Restaurant search query"},
        },
        "required": ["query"],
        "anyOf": [
            {"required": ["addressId"]},
            {"required": ["latitude", "longitude"]},
        ],
    }


def _swiggy_update_food_cart_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "addressId": {"type": "string", "description": "Saved address ID"},
            "latitude": {"type": "number", "description": "Latitude"},
            "longitude": {"type": "number", "description": "Longitude"},
            "restaurantId": {"type": "string", "description": "Restaurant ID"},
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "menu_item_id": {"type": "string"},
                        "quantity": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
                    },
                    "required": ["menu_item_id", "quantity"],
                },
            },
        },
        "required": ["restaurantId", "items"],
        "anyOf": [
            {"required": ["addressId"]},
            {"required": ["latitude", "longitude"]},
        ],
    }


def test_sanitize_tool_json_schema_normalizes_numeric_enum_and_preserves_immutability() -> None:
    original = _swiggy_search_menu_schema()
    snapshot = deepcopy(original)

    sanitized = sanitize_tool_json_schema(original)

    # Original schema must never be mutated in place
    assert original == snapshot

    veg_filter = sanitized["properties"]["vegFilter"]
    assert "enum" not in veg_filter
    assert veg_filter["type"] == "number"
    assert veg_filter["minimum"] == 0
    assert veg_filter["maximum"] == 1
    assert "(Allowed values: 0, 1)" in veg_filter["description"]

    # Valid string-only enums must be preserved
    assert sanitized["properties"]["sortBy"]["enum"] == [
        "RELEVANCE",
        "DELIVERY_TIME",
        "RATING",
    ]

    # Required-only anyOf must be stripped while keeping properties
    assert "anyOf" not in sanitized
    assert "addressId" in sanitized["properties"]
    assert "latitude" in sanitized["properties"]


def test_sanitize_tool_json_schema_handles_bool_enum_and_avoids_duplicate_description() -> None:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "isVeg": {
                "type": "boolean",
                "description": "Veg flag (Allowed values: True, False)",
                "enum": [True, False],
            },
            "flagNoDesc": {
                "type": "boolean",
                "enum": [True, False],
            },
            "typedUnion": {
                "oneOf": [{"type": "string"}, {"type": "integer"}],
            },
        },
        "oneOf": [{"required": ["isVeg"]}, {"required": ["flagNoDesc"]}],
    }

    sanitized = sanitize_tool_json_schema(schema)

    is_veg = sanitized["properties"]["isVeg"]
    assert "enum" not in is_veg
    assert "minimum" not in is_veg
    assert "maximum" not in is_veg
    assert is_veg["description"].lower().count("allowed values:") == 1

    flag_no_desc = sanitized["properties"]["flagNoDesc"]
    assert "enum" not in flag_no_desc
    assert "minimum" not in flag_no_desc
    assert "(Allowed values: True, False)" in flag_no_desc["description"]

    # Required-only top-level oneOf stripped, but typed oneOf preserved
    assert "oneOf" not in sanitized
    assert sanitized["properties"]["typedUnion"]["oneOf"] == [
        {"type": "string"},
        {"type": "integer"},
    ]


def test_sanitized_swiggy_schemas_convert_cleanly_to_genai_declarations() -> None:
    async def _noop(**kwargs: Any) -> str:
        return str(kwargs)

    tools = [
        StructuredTool(
            name="search_menu",
            description="Search Swiggy menu items",
            args_schema=sanitize_tool_json_schema(_swiggy_search_menu_schema()),
            coroutine=_noop,
        ),
        StructuredTool(
            name="search_restaurants",
            description="Search Swiggy restaurants",
            args_schema=sanitize_tool_json_schema(_swiggy_search_restaurants_schema()),
            coroutine=_noop,
        ),
        StructuredTool(
            name="update_food_cart",
            description="Update Swiggy food cart",
            args_schema=sanitize_tool_json_schema(_swiggy_update_food_cart_schema()),
            coroutine=_noop,
        ),
    ]

    genai_tools = convert_to_genai_function_declarations(tools)
    declarations = [decl for gt in genai_tools for decl in (gt.function_declarations or [])]
    names = {decl.name for decl in declarations}
    assert names == {"search_menu", "search_restaurants", "update_food_cart"}


@pytest.mark.asyncio
async def test_load_filtered_platform_tools_filters_and_sanitizes() -> None:
    async def _noop(**kwargs: Any) -> str:
        return str(kwargs)

    search_menu_tool = StructuredTool(
        name="search_menu",
        description="Search Swiggy menu items",
        args_schema=_swiggy_search_menu_schema(),
        coroutine=_noop,
    )
    blocked_order_tool = StructuredTool(
        name="place_food_order",
        description="Place a food order (must be blocked)",
        args_schema={"type": "object", "properties": {}},
        coroutine=_noop,
    )

    mock_session = MagicMock()
    with patch(
        "bhookh.mcp.client.load_mcp_tools",
        new=AsyncMock(return_value=[search_menu_tool, blocked_order_tool]),
    ):
        tools = await load_filtered_platform_tools(Platform.SWIGGY, mock_session)

    assert [t.name for t in tools] == ["search_menu"]
    assert isinstance(tools[0].args_schema, dict)
    assert "enum" not in tools[0].args_schema["properties"]["vegFilter"]
    assert "anyOf" not in tools[0].args_schema

    # Verify the returned tool converts cleanly for Google GenAI
    genai_tools = convert_to_genai_function_declarations(tools)
    declarations = [decl for gt in genai_tools for decl in (gt.function_declarations or [])]
    assert [decl.name for decl in declarations] == ["search_menu"]


def test_sanitize_tool_json_schema_strips_additional_properties_without_warnings(
    caplog: pytest.LogCaptureFixture,
) -> None:
    raw_schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "query": {"type": "string"},
            "filters": {
                "type": "object",
                "additionalProperties": {"type": "string"},
                "properties": {
                    "vegOnly": {"type": "boolean"},
                },
            },
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {"id": {"type": "string"}},
                },
            },
            "additionalProperties": {
                "type": "string",
                "description": "Legitimate parameter literally named additionalProperties",
            },
        },
        "required": ["query"],
    }
    snapshot = deepcopy(raw_schema)

    sanitized = sanitize_tool_json_schema(raw_schema)

    # Original schema must not be mutated
    assert raw_schema == snapshot

    # Schema-level additionalProperties keywords are stripped at every depth
    assert "additionalProperties" not in sanitized
    assert "additionalProperties" not in sanitized["properties"]["filters"]
    assert "additionalProperties" not in sanitized["properties"]["items"]["items"]

    # Legitimate parameter named "additionalProperties" inside properties is preserved
    assert "additionalProperties" in sanitized["properties"]
    assert sanitized["properties"]["additionalProperties"]["type"] == "string"

    async def _noop(**kwargs: Any) -> str:
        return str(kwargs)

    tool = StructuredTool(
        name="search_with_extra_props",
        description="Tool with nested additionalProperties",
        args_schema=sanitized,
        coroutine=_noop,
    )

    with caplog.at_level(logging.WARNING, logger="langchain_google_genai"):
        genai_tools = convert_to_genai_function_declarations([tool])

    declarations = [decl for gt in genai_tools for decl in (gt.function_declarations or [])]
    assert [decl.name for decl in declarations] == ["search_with_extra_props"]
    assert not any("additionalProperties" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_swiggy_interceptor_appends_search_menu_addon_constraints() -> None:
    raw_result = CallToolResult(
        content=[TextContent(type="text", text='Found 1 menu item for "BMT":\n1. B.m.t Sandwich')],
        structuredContent={
            "items": [
                {
                    "menu_item_id": "204032944",
                    "name": "B.m.t Sandwich",
                    "inStock": 1,
                    "addons": [
                        {
                            "groupId": "314224077",
                            "groupName": "Choice Of Bread 15cm",
                            "minAddons": 1,
                            "maxAddons": 1,
                        },
                        {
                            "groupId": "314224081",
                            "groupName": "Make Your Sub Extra Yummy",
                            "minAddons": None,
                            "maxAddons": 4,
                        },
                    ],
                },
                "skip-non-dict",
            ]
        },
        isError=False,
    )
    request = MCPToolCallRequest(
        name="search_menu",
        args={"query": "BMT"},
        server_name="swiggy",
    )

    async def _handler(_req: MCPToolCallRequest) -> CallToolResult:
        return raw_result

    out = await swiggy_structured_content_interceptor(request, _handler)
    assert isinstance(out, CallToolResult)
    assert out.isError is False
    assert out.structuredContent == raw_result.structuredContent
    assert len(out.content) == 2
    assert isinstance(out.content[0], TextContent)
    assert 'Found 1 menu item for "BMT":' in out.content[0].text
    assert isinstance(out.content[1], TextContent)
    summary = out.content[1].text
    assert "B.m.t Sandwich (ID: 204032944, inStock: 1)" in summary
    assert "[REQUIRED] Choice Of Bread 15cm (group:314224077): min=1, max=1" in summary
    assert "[optional] Make Your Sub Extra Yummy (group:314224081): min=0, max=4" in summary


@pytest.mark.asyncio
async def test_swiggy_interceptor_converts_hidden_cart_failure_to_error() -> None:
    raw_result = CallToolResult(
        content=[TextContent(type="text", text="Cart updated.\nCart is empty.")],
        structuredContent={
            "statusCode": 1,
            "statusMessage": "Restaurant may have removed the item(s) from their menu.",
            "titleMessage": "Apologies! one or more items in your cart are no longer available",
            "errorCodes": ["INVALID_ADDON"],
            "successful": False,
            "data": None,
        },
        isError=False,
    )
    request = MCPToolCallRequest(
        name="update_food_cart",
        args={"restaurantId": "1398251"},
        server_name="swiggy",
    )

    async def _handler(_req: MCPToolCallRequest) -> CallToolResult:
        return raw_result

    out = await swiggy_structured_content_interceptor(request, _handler)
    assert isinstance(out, CallToolResult)
    assert out.isError is True
    assert out.structuredContent == raw_result.structuredContent
    assert len(out.content) == 1
    assert isinstance(out.content[0], TextContent)
    text = out.content[0].text
    assert "Swiggy cart update failed." in text
    assert "statusCode=1" in text
    assert "INVALID_ADDON" in text
    assert "Restaurant may have removed the item(s) from their menu." in text
    assert "group_id" in text
    assert "choice_id" in text
    assert "Cart is empty." not in text


@pytest.mark.asyncio
async def test_swiggy_interceptor_passes_through_cart_success_and_other_tools() -> None:
    ok_cart = CallToolResult(
        content=[TextContent(type="text", text="Cart updated.\nItems (1): B.m.t Sandwich")],
        structuredContent={"statusCode": 0, "statusMessage": "CART_UPDATED_SUCCESSFULLY"},
        isError=False,
    )
    req_cart = MCPToolCallRequest(name="update_food_cart", args={}, server_name="swiggy")
    assert (
        await swiggy_structured_content_interceptor(req_cart, AsyncMock(return_value=ok_cart))
        is ok_cart
    )

    other = CallToolResult(
        content=[TextContent(type="text", text="ok")],
        structuredContent={"statusCode": 1},
        isError=False,
    )
    req_other = MCPToolCallRequest(name="search_restaurants", args={}, server_name="swiggy")
    assert (
        await swiggy_structured_content_interceptor(req_other, AsyncMock(return_value=other))
        is other
    )

    already_err = CallToolResult(
        content=[TextContent(type="text", text="boom")],
        structuredContent={"statusCode": 1},
        isError=True,
    )
    assert (
        await swiggy_structured_content_interceptor(req_cart, AsyncMock(return_value=already_err))
        is already_err
    )


@pytest.mark.asyncio
async def test_load_filtered_platform_tools_registers_interceptor_only_for_swiggy() -> None:
    mock_session = MagicMock()
    mock_load = AsyncMock(return_value=[])
    with patch("bhookh.mcp.client.load_mcp_tools", new=mock_load):
        await load_filtered_platform_tools(Platform.SWIGGY, mock_session)
        await load_filtered_platform_tools(Platform.ZOMATO, mock_session)

    swiggy_kwargs = mock_load.call_args_list[0].kwargs
    zomato_kwargs = mock_load.call_args_list[1].kwargs
    assert swiggy_kwargs["tool_interceptors"] == [swiggy_structured_content_interceptor]
    assert zomato_kwargs.get("tool_interceptors") is None
