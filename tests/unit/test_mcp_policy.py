"""Unit tests for deterministic Phase 1 read-only MCP tool safety policy."""

from __future__ import annotations

import pytest
from langchain_core.tools import StructuredTool

from bhookh.auth.models import Platform
from bhookh.mcp.client import filter_allowed_tools
from bhookh.mcp.policy import is_tool_allowed


@pytest.mark.parametrize(
    "tool_name",
    [
        "place_food_order",
        "place_order",
        "zomato_place_order",
        "create_order",
        "submit_order",
        "confirm_order",
        "cancel_order",
        "checkout_cart",
        "initiate_payment",
        "pay_with_upi",
        "upi_collect",
        "create_address",
        "delete_address",
        "add_address",
        "remove_address",
        "update_address",
        "logout_user",
        "delete_account",
        "",
        "   ",
    ],
)
def test_blocked_tools_are_denied(tool_name: str) -> None:
    assert is_tool_allowed(Platform.SWIGGY, tool_name) is False
    assert is_tool_allowed(Platform.ZOMATO, tool_name) is False


@pytest.mark.parametrize(
    "tool_name",
    [
        "get_addresses",
        "get_saved_addresses",
        "search_restaurants",
        "search_menu",
        "get_restaurant_menu",
        "fetch_food_coupons",
        "list_offers",
        "get_food_cart",
        "flush_food_cart",
        "update_food_cart",
        "apply_food_coupon",
        "zomato_get_cart",
        "zomato_add_to_cart",
    ],
)
def test_allowed_discovery_and_cart_tools_are_permitted(tool_name: str) -> None:
    assert is_tool_allowed(Platform.SWIGGY, tool_name) is True
    assert is_tool_allowed(Platform.ZOMATO, tool_name) is True


def test_filter_allowed_tools_strips_order_and_payment_tools() -> None:
    def _noop() -> str:
        return "ok"

    tools = [
        StructuredTool.from_function(func=_noop, name="search_restaurants", description="search"),
        StructuredTool.from_function(func=_noop, name="update_food_cart", description="cart"),
        StructuredTool.from_function(func=_noop, name="place_food_order", description="order"),
        StructuredTool.from_function(func=_noop, name="initiate_upi_payment", description="pay"),
        StructuredTool.from_function(func=_noop, name="delete_address", description="addr"),
    ]
    filtered = filter_allowed_tools(Platform.SWIGGY, tools)
    names = [t.name for t in filtered]
    assert names == ["search_restaurants", "update_food_cart"]
