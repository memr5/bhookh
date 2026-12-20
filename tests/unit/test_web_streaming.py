"""Unit tests for query composition and LangGraph-to-SSE streaming adapter."""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

from bhookh.auth.models import Platform
from bhookh.models.comparison import (
    ComparisonResult,
    FoodQuery,
    LandedCostBreakdown,
    MatchedItemLine,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryIntent,
    RequestedItem,
    RestaurantComparison,
)
from bhookh.web.models import CompareFilters, CompareRequest, ProgressStage
from bhookh.web.streaming import compose_effective_query, stream_comparison


def test_compose_effective_query_combines_context_query_and_filters() -> None:
    plain = CompareRequest(query="Chicken Biryani")
    assert compose_effective_query(plain) == "Chicken Biryani"

    with_all = CompareRequest(
        query="Biryani",
        prior_context="From Meghana Foods",
        filters=CompareFilters(
            dietary="veg",
            max_budget_inr=Decimal("350"),
            fast_delivery=True,
        ),
    )
    composed = compose_effective_query(with_all)
    assert "From Meghana Foods" in composed
    assert "Biryani" in composed
    assert "veg" in composed.lower()
    assert "350.00" in composed
    assert "fast delivery" in composed.lower()

    non_veg = CompareRequest(
        query="Rolls",
        filters=CompareFilters(dietary="non_veg"),
    )
    assert "non-veg" in compose_effective_query(non_veg).lower()


class _FakeGraph:
    def __init__(self, updates: list[dict[str, Any]], *, error: Exception | None = None) -> None:
        self._updates = updates
        self._error = error
        self.received_state: dict[str, Any] | None = None

    async def astream(
        self,
        state: dict[str, Any],
        *,
        stream_mode: str = "updates",
    ) -> AsyncIterator[dict[str, Any]]:
        assert stream_mode == "updates"
        self.received_state = state
        for chunk in self._updates:
            yield chunk
        if self._error is not None:
            raise self._error


def _sample_quote(platform: Platform, total: str) -> PlatformQuote:
    return PlatformQuote(
        platform=platform,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Meghana Foods",
        items=[
            MatchedItemLine(
                requested_name="Chicken Biryani",
                platform_item_name="Boneless Chicken Biryani",
                unit_price_inr=Decimal("320.00"),
            )
        ],
        cost=LandedCostBreakdown(
            item_subtotal_inr=Decimal("320.00"),
            final_payable_inr=Decimal(total),
        ),
    )


async def test_stream_comparison_emits_happy_path_stages_and_result() -> None:
    parsed = FoodQuery(
        raw_query="Chicken Biryani",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )
    swiggy = _sample_quote(Platform.SWIGGY, "365.50")
    zomato = _sample_quote(Platform.ZOMATO, "380.25")
    result = ComparisonResult(
        query=parsed,
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Meghana Foods",
                swiggy=swiggy,
                zomato=zomato,
                cheaper_platform=Platform.SWIGGY,
                savings_inr=Decimal("14.75"),
            )
        ],
    )
    graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"swiggy_node": {"swiggy_quote": swiggy}},
            {"zomato_node": {"zomato_quote": zomato}},
            {"synthesize": {"result": result}},
        ]
    )
    request = CompareRequest(query="Chicken Biryani", address="Home")
    events = [event async for event in stream_comparison(request, graph_builder=lambda: graph)]

    assert graph.received_state == {
        "raw_query": "Chicken Biryani",
        "address_override": "Home",
    }
    stages = [e.stage for e in events]
    assert stages == [
        ProgressStage.PARSING,
        ProgressStage.CHECKING_SWIGGY,
        ProgressStage.CHECKING_ZOMATO,
        ProgressStage.SYNTHESIZING,
        ProgressStage.COMPLETED,
    ]
    assert events[1].platform is Platform.SWIGGY
    assert events[1].platform_status is PlatformQuoteStatus.AVAILABLE
    assert events[2].platform is Platform.ZOMATO
    assert events[2].platform_status is PlatformQuoteStatus.AVAILABLE
    assert events[-1].event == "result"
    assert events[-1].result == result
    assert events[-1].retryable is False


async def test_stream_comparison_order_attempt_skips_platform_checks() -> None:
    parsed = FoodQuery(
        raw_query="Place order for Masala Dosa",
        intent=QueryIntent.ORDER_ATTEMPT,
    )
    result = ComparisonResult(
        query=parsed,
        read_only_refusal="Phase 1 is strictly read-only.",
    )
    graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"synthesize": {"result": result}},
        ]
    )
    request = CompareRequest(query="Place order for Masala Dosa")
    events = [event async for event in stream_comparison(request, graph_builder=lambda: graph)]

    assert [e.stage for e in events] == [
        ProgressStage.PARSING,
        ProgressStage.SYNTHESIZING,
        ProgressStage.COMPLETED,
    ]
    assert events[-1].result is not None
    assert events[-1].result.read_only_refusal == "Phase 1 is strictly read-only."


async def test_stream_comparison_sanitizes_runtime_errors() -> None:
    graph = _FakeGraph(
        [{"parse_query": {"parsed_query": None}}],
        error=RuntimeError("Upstream failed with Bearer secret-token-12345"),
    )
    request = CompareRequest(query="Biryani")
    events = [event async for event in stream_comparison(request, graph_builder=lambda: graph)]

    assert events[0].stage is ProgressStage.PARSING
    assert events[-1].event == "error"
    assert events[-1].stage is ProgressStage.ERROR
    assert events[-1].retryable is True
    assert "secret-token-12345" not in events[-1].message
