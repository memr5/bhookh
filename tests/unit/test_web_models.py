"""Unit tests for web layer Pydantic v2 DTOs."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from pydantic import ValidationError

from bhookh.auth.models import AuthStatus, DeliveryLocation, Platform, PlatformAuthReport
from bhookh.models.comparison import (
    ComparisonResult,
    FoodQuery,
    QueryIntent,
)
from bhookh.web.models import (
    CompareFilters,
    CompareProgressEvent,
    CompareRequest,
    FeedbackRequest,
    FeedbackResponse,
    PlatformAddressSelection,
    PlatformStatusSummary,
    ProgressStage,
    StatusResponse,
)


def test_compare_filters_defaults_and_decimal_quantization() -> None:
    default_filters = CompareFilters()
    assert default_filters.dietary == "any"
    assert default_filters.max_budget_inr is None
    assert default_filters.fast_delivery is False

    filters = CompareFilters(
        dietary="veg",
        max_budget_inr=Decimal("350.556"),
        fast_delivery=True,
    )
    assert filters.max_budget_inr == Decimal("350.56")
    payload = json.loads(filters.model_dump_json())
    assert payload["max_budget_inr"] == "350.56"


@pytest.mark.parametrize("bad_budget", [Decimal("0"), Decimal("-10.00")])
def test_compare_filters_rejects_non_positive_budget(bad_budget: Decimal) -> None:
    with pytest.raises(ValidationError):
        CompareFilters(max_budget_inr=bad_budget)


def test_compare_filters_rejects_invalid_dietary() -> None:
    with pytest.raises(ValidationError):
        CompareFilters.model_validate({"dietary": "vegan"})


def test_platform_address_selection_trims_and_normalizes_blank_values() -> None:
    default_sel = PlatformAddressSelection()
    assert default_sel.swiggy is None
    assert default_sel.zomato is None

    trimmed = PlatformAddressSelection(swiggy="  987654321  ", zomato="  belmondo-7m ")
    assert trimmed.swiggy == "987654321"
    assert trimmed.zomato == "belmondo-7m"

    blank = PlatformAddressSelection(swiggy="   ", zomato="")
    assert blank.swiggy is None
    assert blank.zomato is None

    with pytest.raises(ValidationError):
        PlatformAddressSelection.model_validate({"ubereats": "123"})


def test_compare_request_rejects_removed_legacy_address_field() -> None:
    with pytest.raises(ValidationError):
        CompareRequest.model_validate({"query": "Chicken Biryani", "address": "Home"})


def test_compare_request_trims_fields_and_rejects_blank_query() -> None:
    req = CompareRequest(
        query="  Chicken Biryani  ",
        addresses=PlatformAddressSelection(swiggy="  987654321  ", zomato="  "),
        address_hint="  Prestige Shantiniketan  ",
        prior_context="  From Meghana  ",
    )
    assert req.query == "Chicken Biryani"
    assert req.addresses.swiggy == "987654321"
    assert req.addresses.zomato is None
    assert req.address_hint == "Prestige Shantiniketan"
    assert req.prior_context == "From Meghana"
    assert "address" not in CompareRequest.model_fields
    assert not hasattr(req, "address")

    empty_opt = CompareRequest(query="Dosa", address_hint="   ", prior_context="")
    assert empty_opt.addresses == PlatformAddressSelection()
    assert empty_opt.address_hint is None
    assert empty_opt.prior_context is None

    for bad_query in ("", "   ", "\n\t"):
        with pytest.raises(ValidationError):
            CompareRequest(query=bad_query)


def test_compare_progress_event_serializes_decimal_as_string() -> None:
    result = ComparisonResult(
        query=FoodQuery(
            raw_query="Chicken Biryani",
            intent=QueryIntent.SPECIFIC_DISH,
        )
    )
    event = CompareProgressEvent(
        event="result",
        stage=ProgressStage.COMPLETED,
        message="Comparison ready.",
        result=result,
        retryable=False,
    )
    payload = json.loads(event.model_dump_json())
    assert payload["event"] == "result"
    assert payload["stage"] == "completed"
    assert payload["retryable"] is False
    assert payload["result"]["query"]["raw_query"] == "Chicken Biryani"


def test_platform_status_summary_from_report_strips_secrets() -> None:
    expires = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    loc = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="addr-1",
        label="Home",
        formatted_address="Prestige Shantiniketan, Whitefield",
        building_or_society="Prestige Shantiniketan",
        is_default=True,
    )
    connected_report = PlatformAuthReport(
        platform=Platform.SWIGGY,
        status=AuthStatus.CONNECTED,
        mcp_url="https://mcp.swiggy.com/food",
        has_refresh_token=True,
        expires_at=expires,
        saved_addresses_count=1,
        address_labels=[loc.display_name],
        addresses=[loc],
        detail="Verified via `get_addresses`.",
    )
    summary = PlatformStatusSummary.from_auth_report(connected_report)
    assert summary.platform is Platform.SWIGGY
    assert summary.display_name == "Swiggy Food"
    assert summary.status is AuthStatus.CONNECTED
    assert summary.expires_at == expires
    assert summary.saved_addresses_count == 1
    assert summary.addresses == [loc]
    assert summary.login_command is None
    dumped = summary.model_dump(mode="json")
    assert "has_refresh_token" not in dumped
    assert "mcp_url" not in dumped
    assert "access_token" not in dumped
    assert "refresh_token" not in dumped
    assert dumped["addresses"][0]["badge"] == loc.badge
    assert dumped["addresses"][0]["has_native_id"] is True

    missing_report = PlatformAuthReport(
        platform=Platform.ZOMATO,
        status=AuthStatus.NOT_CONFIGURED,
        mcp_url="https://mcp.zomato.com",
        detail="Not authenticated yet.",
    )
    missing_summary = PlatformStatusSummary.from_auth_report(missing_report)
    assert missing_summary.display_name == "Zomato"
    assert missing_summary.login_command == "bhookh auth login zomato"

    expired_report = PlatformAuthReport(
        platform=Platform.SWIGGY,
        status=AuthStatus.EXPIRED,
        mcp_url="https://mcp.swiggy.com/food",
        detail="Token expired.",
    )
    expired_summary = PlatformStatusSummary.from_auth_report(expired_report)
    assert expired_summary.login_command == "bhookh auth login swiggy"

    status_resp = StatusResponse(
        platforms=[summary, missing_summary],
        any_connected=True,
        cached=True,
        last_refreshed_at=expires,
    )
    assert status_resp.any_connected is True
    assert status_resp.cached is True
    assert status_resp.refresh_warning is None


def test_compare_request_session_id_trimming_and_max_length() -> None:
    default_req = CompareRequest(query="Biryani")
    assert default_req.session_id is None

    trimmed = CompareRequest(query="Biryani", session_id="  550e8400-e29b-41d4-a716-446655440000  ")
    assert trimmed.session_id == "550e8400-e29b-41d4-a716-446655440000"

    blank = CompareRequest(query="Biryani", session_id="   ")
    assert blank.session_id is None

    exact_max = CompareRequest(query="Biryani", session_id="a" * 128)
    assert exact_max.session_id == "a" * 128

    with pytest.raises(ValidationError):
        CompareRequest(query="Biryani", session_id="a" * 129)


def test_compare_progress_event_trace_id_defaults_to_none_and_serializes() -> None:
    progress = CompareProgressEvent(
        event="progress",
        stage=ProgressStage.PARSING,
        message="Parsing...",
    )
    assert progress.trace_id is None
    assert json.loads(progress.model_dump_json())["trace_id"] is None

    trace_id = "0194b8c4-7f2a-7c10-9e42-4d8a7b6c1e20"
    terminal = CompareProgressEvent(
        event="result",
        stage=ProgressStage.COMPLETED,
        message="Comparison ready.",
        trace_id=trace_id,
        retryable=False,
    )
    assert terminal.trace_id == trace_id
    assert json.loads(terminal.model_dump_json())["trace_id"] == trace_id


def test_feedback_request_and_response_validation() -> None:
    trace_uuid = "0194b8c4-7f2a-7c10-9e42-4d8a7b6c1e20"
    req = FeedbackRequest(
        trace_id=UUID(trace_uuid),
        score=1,
        comment="  Exact Swiggy coupon matched!  ",
    )
    assert req.trace_id == UUID(trace_uuid)
    assert req.score == 1
    assert req.comment == "Exact Swiggy coupon matched!"

    blank_comment = FeedbackRequest.model_validate(
        {"trace_id": trace_uuid, "score": 0, "comment": "   "}
    )
    assert blank_comment.score == 0
    assert blank_comment.comment is None

    max_comment = FeedbackRequest.model_validate(
        {"trace_id": trace_uuid, "score": 1, "comment": f"  {'x' * 500}  "}
    )
    assert max_comment.comment == "x" * 500

    for bad_payload in (
        {"trace_id": "not-a-uuid", "score": 1},
        {"trace_id": "", "score": 1},
        {"trace_id": trace_uuid, "score": 2},
        {"trace_id": trace_uuid, "score": -1},
        {"trace_id": trace_uuid, "score": True},
        {"trace_id": trace_uuid, "score": False},
        {"trace_id": trace_uuid, "score": "1"},
        {"trace_id": trace_uuid, "score": 1, "comment": "x" * 501},
        {"trace_id": trace_uuid, "score": 1, "unknown": "field"},
    ):
        with pytest.raises(ValidationError):
            FeedbackRequest.model_validate(bad_payload)

    resp = FeedbackResponse(feedback_id="0194b8c5-1102-7a00-8b1e-9c2d3e4f5a60")
    assert resp.status == "recorded"
    assert resp.feedback_id == "0194b8c5-1102-7a00-8b1e-9c2d3e4f5a60"
    assert resp.model_dump(mode="json") == {
        "status": "recorded",
        "feedback_id": "0194b8c5-1102-7a00-8b1e-9c2d3e4f5a60",
    }
