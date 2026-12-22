"""Unit tests for TokenReductionMiddleware and LookupStage transitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from unittest.mock import MagicMock

import pytest
from langchain.agents.middleware import ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool, tool

from bhookh.agent.middleware import (
    LookupStage,
    TokenReductionMiddleware,
    compact_messages,
    detect_lookup_stage,
)
from bhookh.auth.models import Platform
from bhookh.models.comparison import QueryIntent


def _make_stub_tool(name: str) -> BaseTool:
    """Create a minimal named LangChain tool for middleware scoping tests."""

    @tool(name)
    def _dummy(arg: str = "") -> str:
        """Dummy tool."""
        return arg

    return _dummy


def _swiggy_tools() -> list[BaseTool | dict[str, Any]]:
    return [
        _make_stub_tool(name)
        for name in (
            "search_restaurants",
            "search_menu",
            "get_restaurant_menu",
            "update_food_cart",
            "get_food_cart",
            "fetch_food_coupons",
            "apply_food_coupon",
        )
    ]


def _zomato_tools() -> list[BaseTool | dict[str, Any]]:
    return [
        _make_stub_tool(name)
        for name in (
            "get_restaurants_for_keyword",
            "get_menu_items_listing",
            "get_restaurant_menu_by_categories",
            "create_cart",
        )
    ]


def _make_request(messages: list[Any], tools: list[BaseTool | dict[str, Any]]) -> ModelRequest[Any]:
    return ModelRequest(
        model=MagicMock(),
        messages=messages,
        tools=tools,
        state={"messages": messages},
        runtime=MagicMock(),
    )


def _tool_names(tools: list[Any]) -> set[str]:
    return {t.name for t in tools}


@dataclass
class _DummyCartSnapshot:
    last_cart_text: str | None = None
    last_coupon_text: str | None = None
    has_cart_url: bool = False


class TestDetectLookupStage:
    def test_swiggy_discover_with_only_human_message(self) -> None:
        messages = [HumanMessage(content="I want BMT from Subway")]
        assert detect_lookup_stage(Platform.SWIGGY, QueryIntent.SPECIFIC_DISH, messages) is (
            LookupStage.DISCOVER
        )

    def test_swiggy_menu_after_restaurant_search_succeeds(self) -> None:
        messages = [
            HumanMessage(content="I want BMT from Subway"),
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "search_restaurants", "args": {"query": "Subway"}, "id": "c1"}
                ],
            ),
            ToolMessage(
                content='{"restaurants": [{"id": "12345", "name": "Subway"}]}',
                name="search_restaurants",
                tool_call_id="c1",
            ),
        ]
        assert detect_lookup_stage(Platform.SWIGGY, QueryIntent.SPECIFIC_DISH, messages) is (
            LookupStage.MENU
        )

    def test_swiggy_stays_discover_if_restaurant_search_errors(self) -> None:
        messages = [
            HumanMessage(content="I want BMT from Subway"),
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "search_restaurants", "args": {"query": "Subway"}, "id": "c1"}
                ],
            ),
            ToolMessage(
                content="Error: timeout",
                name="search_restaurants",
                tool_call_id="c1",
                status="error",
            ),
        ]
        assert detect_lookup_stage(Platform.SWIGGY, QueryIntent.SPECIFIC_DISH, messages) is (
            LookupStage.DISCOVER
        )

    def test_swiggy_coupons_after_cart_update_succeeds(self) -> None:
        messages = [
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c2"}],
            ),
            ToolMessage(
                content="Cart updated. TO PAY: 363",
                name="update_food_cart",
                tool_call_id="c2",
            ),
        ]
        assert detect_lookup_stage(Platform.SWIGGY, QueryIntent.SPECIFIC_DISH, messages) is (
            LookupStage.COUPONS
        )

    def test_swiggy_returns_to_menu_when_latest_cart_update_fails(self) -> None:
        messages = [
            AIMessage(
                content="",
                tool_calls=[{"name": "search_menu", "args": {}, "id": "c1"}],
            ),
            ToolMessage(content="Full menu with addons", name="search_menu", tool_call_id="c1"),
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c2"}],
            ),
            ToolMessage(
                content="Cart updated. TO PAY: 300",
                name="update_food_cart",
                tool_call_id="c2",
            ),
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c3"}],
            ),
            ToolMessage(
                content="INVALID_ADDON: select bread",
                name="update_food_cart",
                tool_call_id="c3",
                status="error",
            ),
        ]
        assert detect_lookup_stage(Platform.SWIGGY, QueryIntent.SPECIFIC_DISH, messages) is (
            LookupStage.MENU
        )

    def test_swiggy_synthesize_after_coupon_applied(self) -> None:
        messages = [
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c1"}],
            ),
            ToolMessage(content="TO PAY: 363", name="update_food_cart", tool_call_id="c1"),
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "apply_food_coupon", "args": {"code": "SWIGGYIT"}, "id": "c2"}
                ],
            ),
            ToolMessage(
                content="Discount: -150. New total: 213",
                name="apply_food_coupon",
                tool_call_id="c2",
            ),
        ]
        assert detect_lookup_stage(Platform.SWIGGY, QueryIntent.SPECIFIC_DISH, messages) is (
            LookupStage.SYNTHESIZE
        )

    def test_zomato_transitions_discover_menu_synthesize(self) -> None:
        discover_msgs = [HumanMessage(content="I want BMT from Subway")]
        assert detect_lookup_stage(Platform.ZOMATO, QueryIntent.MULTI_ITEM_MEAL, discover_msgs) is (
            LookupStage.DISCOVER
        )

        menu_msgs = [
            *discover_msgs,
            AIMessage(
                content="",
                tool_calls=[{"name": "get_restaurants_for_keyword", "args": {}, "id": "z1"}],
            ),
            ToolMessage(
                content="Subway found",
                name="get_restaurants_for_keyword",
                tool_call_id="z1",
            ),
        ]
        assert detect_lookup_stage(Platform.ZOMATO, QueryIntent.MULTI_ITEM_MEAL, menu_msgs) is (
            LookupStage.MENU
        )

        synth_msgs = [
            *menu_msgs,
            AIMessage(
                content="",
                tool_calls=[{"name": "create_cart", "args": {}, "id": "z2"}],
            ),
            ToolMessage(
                content="total_amount: 280, cart_url: https://zoma.to/abc",
                name="create_cart",
                tool_call_id="z2",
            ),
        ]
        assert detect_lookup_stage(Platform.ZOMATO, QueryIntent.MULTI_ITEM_MEAL, synth_msgs) is (
            LookupStage.SYNTHESIZE
        )

    def test_zomato_stays_menu_if_create_cart_fails(self) -> None:
        messages = [
            AIMessage(
                content="",
                tool_calls=[{"name": "get_restaurants_for_keyword", "args": {}, "id": "z1"}],
            ),
            ToolMessage(
                content="Subway found", name="get_restaurants_for_keyword", tool_call_id="z1"
            ),
            AIMessage(
                content="",
                tool_calls=[{"name": "create_cart", "args": {}, "id": "z2"}],
            ),
            ToolMessage(
                content="Error: item out of stock",
                name="create_cart",
                tool_call_id="z2",
                status="error",
            ),
        ]
        assert detect_lookup_stage(Platform.ZOMATO, QueryIntent.SPECIFIC_DISH, messages) is (
            LookupStage.MENU
        )

    def test_tool_name_inferred_from_ai_message_when_tool_message_name_missing(self) -> None:
        messages = [
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "call-42"}],
            ),
            ToolMessage(content="Found Subway", tool_call_id="call-42"),
        ]
        assert detect_lookup_stage(Platform.SWIGGY, QueryIntent.SPECIFIC_DISH, messages) is (
            LookupStage.MENU
        )


class TestCompactMessages:
    def test_compacts_superseded_restaurant_and_menu_without_mutating_inputs(self) -> None:
        raw_rest = '{"restaurants": [{"restaurant_id": "98765", "name": "Subway"}]}' * 20
        raw_menu = "Very long menu JSON with addons" * 50
        rest_msg = ToolMessage(content=raw_rest, name="search_restaurants", tool_call_id="c1")
        menu_msg = ToolMessage(content=raw_menu, name="search_menu", tool_call_id="c2")
        cart_msg = ToolMessage(
            content="Cart updated. TO PAY: 363",
            name="update_food_cart",
            tool_call_id="c3",
        )
        original = [
            HumanMessage(content="I want BMT"),
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "c1"}],
            ),
            rest_msg,
            AIMessage(
                content="",
                tool_calls=[{"name": "search_menu", "args": {}, "id": "c2"}],
            ),
            menu_msg,
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c3"}],
            ),
            cart_msg,
        ]

        compacted = compact_messages(
            original,
            platform=Platform.SWIGGY,
            intent=QueryIntent.SPECIFIC_DISH,
        )

        # Original messages and objects are untouched
        assert rest_msg.content == raw_rest
        assert menu_msg.content == raw_menu
        assert original[2].content == raw_rest
        assert original[4].content == raw_menu

        # Exact length and tool_call_id pairing preserved
        assert len(compacted) == len(original)
        assert [getattr(m, "tool_call_id", None) for m in compacted] == [
            getattr(m, "tool_call_id", None) for m in original
        ]

        # Superseded outputs replaced with compact stubs
        assert isinstance(compacted[2], ToolMessage)
        assert "Compacted" in str(compacted[2].content)
        assert "search_restaurants" in str(compacted[2].content)
        assert "98765" in str(compacted[2].content)

        assert isinstance(compacted[4], ToolMessage)
        assert "Compacted" in str(compacted[4].content)
        assert "search_menu" in str(compacted[4].content)

        # Latest cart output preserved verbatim
        assert compacted[6].content == "Cart updated. TO PAY: 363"

    def test_keeps_search_menu_uncompacted_after_failed_update_food_cart(self) -> None:
        raw_menu = "Menu with [REQUIRED] bread group:123 min=1 max=1"
        messages = [
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "c1"}],
            ),
            ToolMessage(content="Subway id=10", name="search_restaurants", tool_call_id="c1"),
            AIMessage(
                content="",
                tool_calls=[{"name": "search_menu", "args": {}, "id": "c2"}],
            ),
            ToolMessage(content=raw_menu, name="search_menu", tool_call_id="c2"),
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c3"}],
            ),
            ToolMessage(
                content="INVALID_ADDON",
                name="update_food_cart",
                tool_call_id="c3",
                status="error",
            ),
        ]

        compacted = compact_messages(
            messages,
            platform=Platform.SWIGGY,
            intent=QueryIntent.SPECIFIC_DISH,
        )

        # Restaurant search IS superseded by search_menu success
        assert "Compacted" in str(compacted[1].content)
        # Menu search MUST stay verbatim so addon retry works
        assert compacted[3].content == raw_menu
        # Error message stays verbatim
        assert compacted[5].content == "INVALID_ADDON"

    def test_collapses_failed_coupon_attempt_after_later_success(self) -> None:
        messages = [
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "apply_food_coupon", "args": {"code": "bad-uuid"}, "id": "c1"}
                ],
            ),
            ToolMessage(
                content="Invalid coupon code",
                name="apply_food_coupon",
                tool_call_id="c1",
                status="error",
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "apply_food_coupon", "args": {"code": "SWIGGYIT"}, "id": "c2"}
                ],
            ),
            ToolMessage(
                content="Coupon applied! Discount: -150",
                name="apply_food_coupon",
                tool_call_id="c2",
            ),
        ]

        compacted = compact_messages(
            messages,
            platform=Platform.SWIGGY,
            intent=QueryIntent.SPECIFIC_DISH,
        )

        assert "Compacted" in str(compacted[1].content)
        assert "apply_food_coupon" in str(compacted[1].content)
        assert compacted[3].content == "Coupon applied! Discount: -150"

    def test_craving_discovery_defers_restaurant_and_menu_compaction_but_collapses_coupons(
        self,
    ) -> None:
        raw_rest = "Candidate restaurants list"
        raw_menu = "Candidate menu list"
        messages = [
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "c1"}],
            ),
            ToolMessage(content=raw_rest, name="search_restaurants", tool_call_id="c1"),
            AIMessage(
                content="",
                tool_calls=[{"name": "search_menu", "args": {}, "id": "c2"}],
            ),
            ToolMessage(content=raw_menu, name="search_menu", tool_call_id="c2"),
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c3"}],
            ),
            ToolMessage(content="Cart updated", name="update_food_cart", tool_call_id="c3"),
            AIMessage(
                content="",
                tool_calls=[{"name": "apply_food_coupon", "args": {}, "id": "c4"}],
            ),
            ToolMessage(
                content="Failed coupon",
                name="apply_food_coupon",
                tool_call_id="c4",
                status="error",
            ),
            AIMessage(
                content="",
                tool_calls=[{"name": "apply_food_coupon", "args": {}, "id": "c5"}],
            ),
            ToolMessage(content="Applied coupon", name="apply_food_coupon", tool_call_id="c5"),
        ]

        compacted = compact_messages(
            messages,
            platform=Platform.SWIGGY,
            intent=QueryIntent.CRAVING_DISCOVERY,
        )

        assert compacted[1].content == raw_rest
        assert compacted[3].content == raw_menu
        assert compacted[5].content == "Cart updated"
        assert "Compacted" in str(compacted[7].content)
        assert compacted[9].content == "Applied coupon"


class TestTokenReductionMiddleware:
    @pytest.mark.asyncio
    async def test_scopes_swiggy_tools_per_stage(self) -> None:
        middleware = TokenReductionMiddleware(
            platform=Platform.SWIGGY,
            intent=QueryIntent.SPECIFIC_DISH,
            cart_snapshot=_DummyCartSnapshot(),
        )
        captured: list[ModelRequest[Any]] = []

        async def _handler(req: ModelRequest[Any]) -> ModelResponse[Any]:
            captured.append(req)
            return ModelResponse(result=[AIMessage(content="ok")])

        # Stage 1: DISCOVER
        await middleware.awrap_model_call(
            _make_request([HumanMessage(content="BMT from Subway")], _swiggy_tools()),
            _handler,
        )
        assert _tool_names(captured[-1].tools) == {"search_restaurants"}

        # Stage 2: MENU
        menu_msgs = [
            HumanMessage(content="BMT from Subway"),
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "c1"}],
            ),
            ToolMessage(content="Subway", name="search_restaurants", tool_call_id="c1"),
        ]
        await middleware.awrap_model_call(_make_request(menu_msgs, _swiggy_tools()), _handler)
        assert _tool_names(captured[-1].tools) == {
            "search_menu",
            "get_restaurant_menu",
            "update_food_cart",
            "get_food_cart",
        }

        # Stage 3: COUPONS
        coupon_msgs = [
            *menu_msgs,
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c2"}],
            ),
            ToolMessage(content="TO PAY: 363", name="update_food_cart", tool_call_id="c2"),
        ]
        await middleware.awrap_model_call(_make_request(coupon_msgs, _swiggy_tools()), _handler)
        assert _tool_names(captured[-1].tools) == {
            "fetch_food_coupons",
            "apply_food_coupon",
            "get_food_cart",
            "update_food_cart",
        }

        # Stage 4: SYNTHESIZE -> tools=[]
        synth_msgs = [
            *coupon_msgs,
            AIMessage(
                content="",
                tool_calls=[{"name": "apply_food_coupon", "args": {}, "id": "c3"}],
            ),
            ToolMessage(content="Discount: -150", name="apply_food_coupon", tool_call_id="c3"),
        ]
        await middleware.awrap_model_call(_make_request(synth_msgs, _swiggy_tools()), _handler)
        assert captured[-1].tools == []

    @pytest.mark.asyncio
    async def test_scopes_zomato_tools_and_synthesize_empty(self) -> None:
        middleware = TokenReductionMiddleware(
            platform=Platform.ZOMATO,
            intent=QueryIntent.SPECIFIC_DISH,
            cart_snapshot=_DummyCartSnapshot(),
        )
        captured: list[ModelRequest[Any]] = []

        async def _handler(req: ModelRequest[Any]) -> ModelResponse[Any]:
            captured.append(req)
            return ModelResponse(result=[AIMessage(content="ok")])

        await middleware.awrap_model_call(
            _make_request([HumanMessage(content="BMT")], _zomato_tools()),
            _handler,
        )
        assert _tool_names(captured[-1].tools) == {"get_restaurants_for_keyword"}

        msgs = [
            HumanMessage(content="BMT"),
            AIMessage(
                content="",
                tool_calls=[{"name": "get_restaurants_for_keyword", "args": {}, "id": "z1"}],
            ),
            ToolMessage(content="Subway", name="get_restaurants_for_keyword", tool_call_id="z1"),
            AIMessage(
                content="",
                tool_calls=[{"name": "create_cart", "args": {}, "id": "z2"}],
            ),
            ToolMessage(content="total_amount: 280", name="create_cart", tool_call_id="z2"),
        ]
        await middleware.awrap_model_call(_make_request(msgs, _zomato_tools()), _handler)
        assert captured[-1].tools == []

    @pytest.mark.asyncio
    async def test_empty_stage_fallback_exposes_all_live_tools(self) -> None:
        middleware = TokenReductionMiddleware(
            platform=Platform.SWIGGY,
            intent=QueryIntent.SPECIFIC_DISH,
            cart_snapshot=_DummyCartSnapshot(),
        )
        renamed_tools: list[BaseTool | dict[str, Any]] = [
            _make_stub_tool("find_restaurants_v2"),
            _make_stub_tool("browse_v2"),
        ]
        captured: list[ModelRequest[Any]] = []

        async def _handler(req: ModelRequest[Any]) -> ModelResponse[Any]:
            captured.append(req)
            return ModelResponse(result=[AIMessage(content="ok")])

        await middleware.awrap_model_call(
            _make_request([HumanMessage(content="BMT")], renamed_tools),
            _handler,
        )
        assert _tool_names(captured[-1].tools) == {"find_restaurants_v2", "browse_v2"}

    @pytest.mark.asyncio
    async def test_craving_discovery_keeps_all_live_tools(self) -> None:
        middleware = TokenReductionMiddleware(
            platform=Platform.SWIGGY,
            intent=QueryIntent.CRAVING_DISCOVERY,
            cart_snapshot=_DummyCartSnapshot(),
        )
        tools = _swiggy_tools()
        captured: list[ModelRequest[Any]] = []

        async def _handler(req: ModelRequest[Any]) -> ModelResponse[Any]:
            captured.append(req)
            return ModelResponse(result=[AIMessage(content="ok")])

        msgs = [
            HumanMessage(content="craving biryani"),
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "c1"}],
            ),
            ToolMessage(
                content="List of 5 biryani places", name="search_restaurants", tool_call_id="c1"
            ),
            AIMessage(
                content="",
                tool_calls=[{"name": "update_food_cart", "args": {}, "id": "c2"}],
            ),
            ToolMessage(content="Cart updated", name="update_food_cart", tool_call_id="c2"),
        ]
        await middleware.awrap_model_call(_make_request(msgs, tools), _handler)
        assert _tool_names(captured[-1].tools) == _tool_names(tools)
        assert captured[-1].messages[2].content == "List of 5 biryani places"

    @pytest.mark.asyncio
    async def test_requires_cart_snapshot(self) -> None:
        import inspect

        with pytest.raises(TypeError):
            inspect.signature(TokenReductionMiddleware).bind(
                platform=Platform.SWIGGY,
                intent=QueryIntent.SPECIFIC_DISH,
            )

    @pytest.mark.asyncio
    async def test_accepts_cart_snapshot_hint(self) -> None:
        snapshot = _DummyCartSnapshot(last_cart_text="TO PAY: 363")
        middleware = TokenReductionMiddleware(
            platform=Platform.SWIGGY,
            intent=QueryIntent.SPECIFIC_DISH,
            cart_snapshot=snapshot,
        )
        captured: list[ModelRequest[Any]] = []

        async def _handler(req: ModelRequest[Any]) -> ModelResponse[Any]:
            captured.append(req)
            return ModelResponse(result=[AIMessage(content="ok")])

        msgs = [
            HumanMessage(content="BMT"),
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "c1"}],
            ),
            ToolMessage(content="Subway", name="search_restaurants", tool_call_id="c1"),
        ]
        await middleware.awrap_model_call(_make_request(msgs, _swiggy_tools()), _handler)
        assert _tool_names(captured[-1].tools) == {
            "search_menu",
            "get_restaurant_menu",
            "update_food_cart",
            "get_food_cart",
        }

    @pytest.mark.asyncio
    async def test_enforces_tool_choice_and_clears_response_format_on_turn1_discover(
        self,
    ) -> None:
        sentinel_format = MagicMock()
        captured: list[ModelRequest[Any]] = []

        async def _handler(req: ModelRequest[Any]) -> ModelResponse[Any]:
            captured.append(req)
            return ModelResponse(result=[AIMessage(content="ok")])

        for platform, tools, expected_tool in (
            (Platform.SWIGGY, _swiggy_tools(), "search_restaurants"),
            (Platform.ZOMATO, _zomato_tools(), "get_restaurants_for_keyword"),
        ):
            middleware = TokenReductionMiddleware(
                platform=platform,
                intent=QueryIntent.SPECIFIC_DISH,
                cart_snapshot=_DummyCartSnapshot(),
            )
            req = _make_request([HumanMessage(content="BMT from Subway")], tools).override(
                response_format=sentinel_format
            )
            await middleware.awrap_model_call(req, _handler)
            assert captured[-1].tool_choice == expected_tool
            assert captured[-1].response_format is None
            assert _tool_names(captured[-1].tools) == {expected_tool}

    @pytest.mark.asyncio
    async def test_does_not_enforce_tool_choice_after_failed_discover_attempt(self) -> None:
        sentinel_format = MagicMock()
        middleware = TokenReductionMiddleware(
            platform=Platform.SWIGGY,
            intent=QueryIntent.SPECIFIC_DISH,
            cart_snapshot=_DummyCartSnapshot(),
        )
        captured: list[ModelRequest[Any]] = []

        async def _handler(req: ModelRequest[Any]) -> ModelResponse[Any]:
            captured.append(req)
            return ModelResponse(result=[AIMessage(content="ok")])

        msgs = [
            HumanMessage(content="BMT from Subway"),
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "c1"}],
            ),
            ToolMessage(
                content="Error: timeout",
                name="search_restaurants",
                tool_call_id="c1",
                status="error",
            ),
        ]
        req = _make_request(msgs, _swiggy_tools()).override(response_format=sentinel_format)
        await middleware.awrap_model_call(req, _handler)
        assert captured[-1].tool_choice is None
        assert captured[-1].response_format is sentinel_format

    @pytest.mark.asyncio
    async def test_does_not_enforce_tool_choice_on_later_stages_or_craving_discovery(self) -> None:
        sentinel_format = MagicMock()
        captured: list[ModelRequest[Any]] = []

        async def _handler(req: ModelRequest[Any]) -> ModelResponse[Any]:
            captured.append(req)
            return ModelResponse(result=[AIMessage(content="ok")])

        swiggy_mw = TokenReductionMiddleware(
            platform=Platform.SWIGGY,
            intent=QueryIntent.SPECIFIC_DISH,
            cart_snapshot=_DummyCartSnapshot(),
        )
        menu_msgs = [
            HumanMessage(content="BMT"),
            AIMessage(
                content="",
                tool_calls=[{"name": "search_restaurants", "args": {}, "id": "c1"}],
            ),
            ToolMessage(content="Subway", name="search_restaurants", tool_call_id="c1"),
        ]
        await swiggy_mw.awrap_model_call(
            _make_request(menu_msgs, _swiggy_tools()).override(response_format=sentinel_format),
            _handler,
        )
        assert captured[-1].tool_choice is None
        assert captured[-1].response_format is sentinel_format

        craving_mw = TokenReductionMiddleware(
            platform=Platform.SWIGGY,
            intent=QueryIntent.CRAVING_DISCOVERY,
            cart_snapshot=_DummyCartSnapshot(),
        )
        await craving_mw.awrap_model_call(
            _make_request([HumanMessage(content="craving biryani")], _swiggy_tools()).override(
                response_format=sentinel_format
            ),
            _handler,
        )
        assert captured[-1].tool_choice is None
        assert captured[-1].response_format is sentinel_format
