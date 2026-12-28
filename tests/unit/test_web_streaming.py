"""Unit tests for query composition and LangGraph-to-SSE streaming adapter."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

import langsmith as ls
import pytest
from pydantic import SecretStr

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
from bhookh.web.streaming import (
    compose_effective_query,
    sanitize_error_message,
    stream_comparison,
)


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
        self.received_config: dict[str, Any] | None = None

    async def astream(
        self,
        state: dict[str, Any],
        *,
        config: dict[str, Any] | None = None,
        stream_mode: str = "updates",
    ) -> AsyncIterator[dict[str, Any]]:
        assert stream_mode == "updates"
        self.received_state = state
        self.received_config = config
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
    assert events[-1].trace_id is None
    assert "secret-token-12345" not in events[-1].message


async def test_stream_comparison_disabled_tracing_makes_zero_client_calls_and_omits_trace_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(raw_query="Chicken Biryani", intent=QueryIntent.SPECIFIC_DISH)
    result = ComparisonResult(query=parsed)
    graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"synthesize": {"result": result}},
        ]
    )

    def _forbid_client(*_args: Any, **_kwargs: Any) -> Any:
        msg = "LangSmith client must not be instantiated when tracing is disabled."
        raise AssertionError(msg)

    monkeypatch.setattr("langsmith.Client", _forbid_client)
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: graph,
    )

    events = [
        event
        async for event in stream_comparison(
            CompareRequest(query="Chicken Biryani", session_id="tab-disabled-1"),
            model_name=settings.model,
            settings=settings,
        )
    ]

    assert graph.received_config == {}
    assert all(ev.trace_id is None for ev in events)
    assert events[-1].event == "result"
    assert events[-1].result is not None
    assert "trace_id" not in ComparisonResult.model_fields


@pytest.mark.parametrize("provided_session_id", ["tab-session-123", None])
async def test_stream_comparison_enabled_tracing_forwards_thread_id_and_emits_terminal_trace_id(
    provided_session_id: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("lsv2_pt_web_stream_test_key"),
    )
    fake_client = MagicMock(spec=ls.Client)
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: fake_client,
    )

    parsed = FoodQuery(raw_query="Masala Dosa", intent=QueryIntent.SPECIFIC_DISH)
    swiggy = _sample_quote(Platform.SWIGGY, "190.00")
    zomato = _sample_quote(Platform.ZOMATO, "210.00")
    result = ComparisonResult(
        query=parsed,
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="MTR",
                swiggy=swiggy,
                zomato=zomato,
                cheaper_platform=Platform.SWIGGY,
                savings_inr=Decimal("20.00"),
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
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: graph,
    )

    request = CompareRequest(
        query="Masala Dosa",
        session_id=provided_session_id,
        address_hint="Work",
    )
    events = [
        event
        async for event in stream_comparison(
            request,
            model_name=settings.model,
            settings=settings,
        )
    ]

    assert graph.received_config is not None
    thread_id = graph.received_config["metadata"]["thread_id"]
    if provided_session_id is not None:
        assert thread_id == provided_session_id
    else:
        assert UUID(thread_id)

    # Progress frames MUST leave trace_id as None; only terminal result frame populates trace_id.
    assert all(ev.trace_id is None for ev in events[:-1])
    terminal = events[-1]
    assert terminal.event == "result"
    assert terminal.trace_id is not None
    assert UUID(terminal.trace_id)
    assert terminal.result is not None
    assert "trace_id" not in terminal.result.model_dump(mode="json")


async def test_stream_comparison_enabled_tracing_error_frame_omits_trace_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("lsv2_pt_web_stream_err_key"),
    )
    fake_client = MagicMock(spec=ls.Client)
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: fake_client,
    )
    graph = _FakeGraph(
        [{"parse_query": {"parsed_query": None}}],
        error=RuntimeError("Upstream boom"),
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: graph,
    )

    events = [
        event
        async for event in stream_comparison(
            CompareRequest(query="Biryani", session_id="tab-err-1"),
            model_name=settings.model,
            settings=settings,
        )
    ]
    assert events[-1].event == "error"
    assert all(ev.trace_id is None for ev in events)


def test_sanitize_error_message_redacts_langsmith_keys_and_oauth_code() -> None:
    fake_ls_pt_key = "lsv2_pt_" + "1234567890abcdef" * 2
    fake_ls_legacy_key = "ls__" + "1234567890abcdef" * 2
    raw = (
        "Failed calling https://auth.example/cb?code=oauth_secret_98765 "
        f"with {fake_ls_pt_key} and "
        f"{fake_ls_legacy_key} and Bearer my-tok-999"
    )
    sanitized = sanitize_error_message(raw)
    assert "oauth_secret_98765" not in sanitized
    assert fake_ls_pt_key not in sanitized
    assert fake_ls_legacy_key not in sanitized
    assert "my-tok-999" not in sanitized


async def test_stream_comparison_records_error_on_exception_and_missing_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("lsv2_pt_web_stream_record_err_key"),
    )
    recorded_errors: list[str] = []

    class _RecordingHandle:
        def __init__(self) -> None:
            self.trace_id: str | None = "0194b8c4-7f2a-7c10-9e42-4d8a7b6c1e20"
            self.thread_id: str | None = "tab-err-thread"
            self.run_config: dict[str, Any] = {"metadata": {"thread_id": "tab-err-thread"}}

        def record_outcome(self, _result: ComparisonResult) -> None:
            return None

        def record_error(self, message: str) -> None:
            recorded_errors.append(message)

    @contextmanager
    def _fake_ctx(**_kwargs: Any) -> Any:
        yield _RecordingHandle()

    monkeypatch.setattr("bhookh.web.streaming.comparison_tracing_context", _fake_ctx)

    # Path 1: runtime exception inside graph.astream
    err_graph = _FakeGraph(
        [{"parse_query": {"parsed_query": None}}],
        error=RuntimeError("Upstream failed with lsv2_pt_supersecretkey1234567890"),
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: err_graph,
    )
    events_exc = [
        ev
        async for ev in stream_comparison(
            CompareRequest(query="Biryani"),
            model_name=settings.model,
            settings=settings,
        )
    ]
    assert events_exc[-1].event == "error"
    assert len(recorded_errors) == 1
    assert "lsv2_pt_supersecretkey1234567890" not in recorded_errors[0]

    # Path 2: graph completes without synthesizing a ComparisonResult
    empty_graph = _FakeGraph([{"parse_query": {"parsed_query": None}}])
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: empty_graph,
    )
    events_missing = [
        ev
        async for ev in stream_comparison(
            CompareRequest(query="Dosa"),
            model_name=settings.model,
            settings=settings,
        )
    ]
    assert events_missing[-1].event == "error"
    assert len(recorded_errors) == 2
    assert "without a result" in recorded_errors[1]
