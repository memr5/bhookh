"""Unit tests for query composition and LangGraph-to-SSE streaming adapter."""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

import pytest

from bhookh.auth.models import DeliveryLocation, Platform
from bhookh.config import BhookhSettings
from bhookh.models.comparison import (
    ComparisonResult,
    FoodQuery,
    LandedCostBreakdown,
    MatchedItemLine,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryIntent,
    RequestedItem,
    ResolvedAddress,
    RestaurantComparison,
)
from bhookh.web.models import (
    CompareFilters,
    CompareRequest,
    PlatformAddressSelection,
    ProgressStage,
)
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


async def test_stream_comparison_emits_happy_path_stages_and_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(
        raw_query="Chicken Biryani",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )
    swiggy = _sample_quote(Platform.SWIGGY, "365.50")
    zomato = _sample_quote(Platform.ZOMATO, "380.25")
    sw_resolved = ResolvedAddress(
        platform=Platform.SWIGGY,
        address_id="987654321",
        badge="shantiniketan-4k",
        label="Friends and Family",
        display_name="Friends and Family — Prestige Shantiniketan",
        formatted_address="Flat 402, Prestige Shantiniketan, Whitefield",
        used_default=False,
    )
    zm_resolved = ResolvedAddress(
        platform=Platform.ZOMATO,
        address_id="zm-55512",
        badge="belmondo-7m",
        label="Home",
        display_name="Home — Lodha Belmondo",
        formatted_address="Tower 3, Lodha Belmondo, Pune",
        used_default=True,
        warning="Address 'Prestige Shantiniketan' not found; fell back to 'Home — Lodha Belmondo' (belmondo-7m).",
    )
    result = ComparisonResult(
        query=parsed,
        resolved_addresses={
            Platform.SWIGGY: sw_resolved,
            Platform.ZOMATO: zm_resolved,
        },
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
    request = CompareRequest(
        query="Chicken Biryani",
        addresses=PlatformAddressSelection(swiggy="987654321", zomato=None),
        address_hint="Prestige Shantiniketan",
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: graph,
    )
    events = [
        event
        async for event in stream_comparison(
            request,
            model_name=settings.model,
            settings=settings,
        )
    ]

    assert graph.received_state == {
        "raw_query": "Chicken Biryani",
        "swiggy_address_id": "987654321",
        "zomato_address_id": None,
        "address_hint_override": "Prestige Shantiniketan",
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
    assert events[-1].result is not None
    assert events[-1].result.resolved_addresses[Platform.SWIGGY].badge == "shantiniketan-4k"
    assert events[-1].result.resolved_addresses[Platform.ZOMATO].warning is not None
    assert events[-1].retryable is False


async def test_stream_comparison_serializes_ambiguous_addresses_in_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(
        raw_query="Chicken Biryani",
        intent=QueryIntent.SPECIFIC_DISH,
        items=[RequestedItem(name="Chicken Biryani")],
    )
    cand_a = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="sw-101",
        label="Friends and Family",
        formatted_address="Flat 402, Prestige Shantiniketan, Whitefield",
        building_or_society="Prestige Shantiniketan",
    )
    cand_b = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="sw-202",
        label="Friends and Family",
        formatted_address="Tower 3, Lodha Belmondo, Pune",
        building_or_society="Lodha Belmondo",
    )
    result = ComparisonResult(
        query=parsed,
        ambiguous_addresses={Platform.SWIGGY: [cand_a, cand_b]},
        clarification_needed=True,
        clarification_question="Multiple Swiggy Food addresses match 'Friends and Family'.",
    )
    graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"synthesize": {"result": result}},
        ]
    )
    request = CompareRequest(query="Chicken Biryani", address_hint="Friends and Family")
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: graph,
    )
    events = [
        event
        async for event in stream_comparison(
            request,
            model_name=settings.model,
            settings=settings,
        )
    ]

    assert graph.received_state == {
        "raw_query": "Chicken Biryani",
        "swiggy_address_id": None,
        "zomato_address_id": None,
        "address_hint_override": "Friends and Family",
    }
    assert events[-1].event == "result"
    assert events[-1].result is not None
    assert len(events[-1].result.ambiguous_addresses[Platform.SWIGGY]) == 2
    assert events[-1].result.ambiguous_addresses[Platform.SWIGGY][0].badge == cand_a.badge


async def test_stream_comparison_order_attempt_skips_platform_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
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
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: graph,
    )
    events = [
        event
        async for event in stream_comparison(
            request,
            model_name=settings.model,
            settings=settings,
        )
    ]

    assert [e.stage for e in events] == [
        ProgressStage.PARSING,
        ProgressStage.SYNTHESIZING,
        ProgressStage.COMPLETED,
    ]
    assert events[-1].result is not None
    assert events[-1].result.read_only_refusal == "Phase 1 is strictly read-only."


async def test_stream_comparison_sanitizes_runtime_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    graph = _FakeGraph(
        [{"parse_query": {"parsed_query": None}}],
        error=RuntimeError("Upstream failed with Bearer secret-token-12345"),
    )
    request = CompareRequest(query="Biryani")
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: graph,
    )
    events = [
        event
        async for event in stream_comparison(
            request,
            model_name=settings.model,
            settings=settings,
        )
    ]

    assert events[0].stage is ProgressStage.PARSING
    assert events[-1].event == "error"
    assert events[-1].stage is ProgressStage.ERROR
    assert events[-1].retryable is True
    assert "secret-token-12345" not in events[-1].message
