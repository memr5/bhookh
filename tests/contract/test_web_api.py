"""Contract tests for the HTTP & SSE web API (`src/bhookh/web/app.py`)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from starlette.testclient import TestClient

from bhookh.auth.models import AuthStatus, DeliveryLocation, Platform, PlatformAuthReport
from bhookh.config import BhookhSettings
from bhookh.models.comparison import (
    ComparisonResult,
    CouponApplied,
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
from bhookh.web.app import create_web_app


class _FakeAuthService:
    def __init__(self, responses: list[list[PlatformAuthReport]]) -> None:
        self._responses = list(responses)
        self.calls = 0

    async def status(
        self,
        platforms: list[Platform],
        *,
        offline: bool,
    ) -> list[PlatformAuthReport]:
        del platforms, offline
        self.calls += 1
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]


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
        self.received_state = state
        self.received_config = config
        for chunk in self._updates:
            yield chunk
        if self._error is not None:
            raise self._error


def _parse_sse_events(raw_body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    current_event = "message"
    data_lines: list[str] = []
    for line in raw_body.splitlines():
        if line == "":
            if data_lines:
                events.append((current_event, json.loads("\n".join(data_lines))))
            current_event = "message"
            data_lines = []
        elif line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].strip())
    if data_lines:
        events.append((current_event, json.loads("\n".join(data_lines))))
    return events


def _make_auth_report(
    platform: Platform,
    status: AuthStatus,
    *,
    detail: str | None = None,
    addresses: list[DeliveryLocation] | None = None,
) -> PlatformAuthReport:
    return PlatformAuthReport(
        platform=platform,
        status=status,
        mcp_url=f"https://mcp.{platform.value}.example/mcp",
        has_refresh_token=status is AuthStatus.CONNECTED,
        expires_at=datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
        if status is AuthStatus.CONNECTED
        else None,
        saved_addresses_count=len(addresses) if addresses is not None else None,
        addresses=addresses or [],
        detail=detail,
    )


def _make_quote(
    platform: Platform,
    status: PlatformQuoteStatus = PlatformQuoteStatus.AVAILABLE,
    *,
    final_total: str = "365.50",
    variant: str | None = "Full",
    missing_items: list[str] | None = None,
    cart_url: str | None = None,
    status_reason: str | None = None,
) -> PlatformQuote:
    if status is not PlatformQuoteStatus.AVAILABLE:
        return PlatformQuote(
            platform=platform,
            status=status,
            status_reason=status_reason,
        )
    return PlatformQuote(
        platform=platform,
        status=status,
        restaurant_name="Meghana Foods",
        branch_locality="Indiranagar",
        rating=4.5,
        distance_km=2.3,
        eta_minutes="25-30 mins",
        items=[
            MatchedItemLine(
                requested_name="Chicken Biryani",
                platform_item_name="Chicken Boneless Biryani",
                quantity=1,
                unit_price_inr=Decimal("320.00"),
                variant=variant,
                is_veg=False,
            )
        ],
        missing_items=missing_items or [],
        cost=LandedCostBreakdown(
            item_subtotal_inr=Decimal("320.00"),
            packaging_fee_inr=Decimal("15.00"),
            delivery_fee_inr=Decimal("20.00"),
            surge_fee_inr=Decimal("10.00"),
            platform_fee_inr=Decimal("6.00"),
            taxes_gst_inr=Decimal("14.50"),
            coupon=CouponApplied(code="SAVE20", discount_inr=Decimal("20.00")),
            final_payable_inr=Decimal(final_total),
            nearby_threshold_offer="Add ₹80 more for ₹50 off",
        ),
        cart_url=cart_url,
    )


# ---------------------------------------------------------------------------
# Health & US1: POST /api/compare happy path & validation (T012)
# ---------------------------------------------------------------------------


def test_health_endpoint_returns_ok_with_no_store() -> None:
    settings = BhookhSettings()
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    assert resp.headers["cache-control"] == "no-store"


def test_compare_happy_path_streams_sse_with_exact_decimal_strings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )
    swiggy = _make_quote(
        Platform.SWIGGY,
        final_total="365.50",
        cart_url="https://www.swiggy.com/checkout",
    )
    zomato = _make_quote(
        Platform.ZOMATO,
        final_total="380.25",
        cart_url="https://www.zomato.com/cart",
    )
    result = ComparisonResult(
        query=parsed,
        resolved_addresses={
            Platform.SWIGGY: ResolvedAddress(
                platform=Platform.SWIGGY,
                address_id="987654321",
                badge="shantiniketan-4k",
                label="Home",
                display_name="Home — Prestige Shantiniketan",
                formatted_address="Flat 402, Prestige Shantiniketan, Whitefield",
                used_default=False,
            ),
            Platform.ZOMATO: ResolvedAddress(
                platform=Platform.ZOMATO,
                address_id="zm-55512",
                badge="belmondo-7m",
                label="Home",
                display_name="Home — Lodha Belmondo",
                formatted_address="Tower 3, Lodha Belmondo, Pune",
                used_default=True,
                warning="Address 'Prestige Shantiniketan' not found; fell back to 'Home — Lodha Belmondo' (belmondo-7m).",
            ),
        },
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Meghana Foods",
                branch_locality="Indiranagar",
                swiggy=swiggy,
                zomato=zomato,
                cheaper_platform=Platform.SWIGGY,
                savings_inr=Decimal("14.75"),
            )
        ],
    )
    fake_graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"swiggy_node": {"swiggy_quote": swiggy}},
            {"zomato_node": {"zomato_quote": zomato}},
            {"synthesize": {"result": result}},
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: fake_graph,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post(
        "/api/compare",
        json={
            "query": "Chicken Biryani from Meghana Foods",
            "addresses": {"swiggy": "987654321", "zomato": None},
            "address_hint": None,
            "filters": {"dietary": "non_veg", "max_budget_inr": "500.00", "fast_delivery": True},
        },
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]
    assert resp.headers["cache-control"] == "no-store"
    assert fake_graph.received_state is not None
    assert fake_graph.received_state["swiggy_address_id"] == "987654321"
    assert fake_graph.received_state["zomato_address_id"] is None
    assert fake_graph.received_state["address_hint_override"] is None

    events = _parse_sse_events(resp.text)
    assert [e[0] for e in events] == ["progress", "progress", "progress", "progress", "result"]
    assert [e[1]["stage"] for e in events] == [
        "parsing",
        "checking_swiggy",
        "checking_zomato",
        "synthesizing",
        "completed",
    ]
    result_payload = events[-1][1]["result"]
    assert events[-1][1]["trace_id"] is None
    assert "trace_id" not in result_payload
    assert all(ev[1]["trace_id"] is None for ev in events[:-1])
    assert fake_graph.received_config == {}
    assert "resolved_address_label" not in result_payload
    assert result_payload["resolved_addresses"]["swiggy"]["badge"] == "shantiniketan-4k"
    assert result_payload["resolved_addresses"]["swiggy"]["used_default"] is False
    assert result_payload["resolved_addresses"]["zomato"]["used_default"] is True
    assert "belmondo-7m" in result_payload["resolved_addresses"]["zomato"]["warning"]
    assert result_payload["ambiguous_addresses"] == {}
    comp = result_payload["comparisons"][0]
    assert comp["cheaper_platform"] == "swiggy"
    assert comp["savings_inr"] == "14.75"
    assert comp["swiggy"]["cost"]["final_payable_inr"] == "365.50"
    assert comp["zomato"]["cost"]["final_payable_inr"] == "380.25"
    assert "access_token" not in resp.text
    assert "refresh_token" not in resp.text
    assert "GOOGLE_API_KEY" not in resp.text


def test_compare_ambiguous_address_hint_returns_structured_candidates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(raw_query="Chicken Biryani", intent=QueryIntent.SPECIFIC_DISH)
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
    fake_graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"synthesize": {"result": result}},
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: fake_graph,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post(
        "/api/compare",
        json={"query": "Chicken Biryani", "address_hint": "  Friends and Family  "},
    )
    assert resp.status_code == 200
    assert fake_graph.received_state is not None
    assert fake_graph.received_state["address_hint_override"] == "Friends and Family"
    assert fake_graph.received_state["swiggy_address_id"] is None
    assert fake_graph.received_state["zomato_address_id"] is None

    events = _parse_sse_events(resp.text)
    payload = events[-1][1]["result"]
    assert payload["clarification_needed"] is True
    assert len(payload["ambiguous_addresses"]["swiggy"]) == 2
    assert payload["ambiguous_addresses"]["swiggy"][0]["badge"] == cand_a.badge
    assert payload["ambiguous_addresses"]["swiggy"][0]["has_native_id"] is True


@pytest.mark.parametrize(
    "payload",
    [
        {"query": ""},
        {"query": "   \n  "},
        {"query": "Biryani", "filters": {"dietary": "vegan"}},
        {"query": "Biryani", "filters": {"max_budget_inr": 0}},
        {"query": "Biryani", "filters": {"max_budget_inr": -50}},
        {"query": "Biryani", "address": "Home"},
        {"query": "Biryani", "addresses": {"ubereats": "123"}},
        {},
    ],
)
def test_compare_validation_errors_return_422(payload: dict[str, Any]) -> None:
    settings = BhookhSettings()
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)
    resp = client.post("/api/compare", json=payload)
    assert resp.status_code == 422
    assert resp.headers["cache-control"] == "no-store"


def test_compare_invalid_json_returns_422() -> None:
    settings = BhookhSettings()
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)
    resp = client.post(
        "/api/compare",
        content="{not-json",
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 422
    assert resp.headers["cache-control"] == "no-store"


# ---------------------------------------------------------------------------
# US2: Non-happy-path comparison outcomes (T017)
# ---------------------------------------------------------------------------


def test_compare_order_attempt_short_circuits_with_read_only_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(raw_query="Place order for Masala Dosa", intent=QueryIntent.ORDER_ATTEMPT)
    result = ComparisonResult(
        query=parsed,
        read_only_refusal="Phase 1 is strictly read-only. Orders cannot be placed.",
    )
    fake_graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"synthesize": {"result": result}},
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: fake_graph,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post("/api/compare", json={"query": "Place order for Masala Dosa"})
    events = _parse_sse_events(resp.text)
    assert [e[1]["stage"] for e in events] == ["parsing", "synthesizing", "completed"]
    assert events[-1][1]["result"]["read_only_refusal"] == result.read_only_refusal


def test_compare_clarification_preserves_prior_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(raw_query="From Meghana Chicken", intent=QueryIntent.SPECIFIC_DISH)
    result = ComparisonResult(
        query=parsed,
        clarification_needed=True,
        clarification_question="Which biryani portion do you prefer: Half or Full?",
    )
    fake_graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"synthesize": {"result": result}},
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: fake_graph,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post(
        "/api/compare",
        json={"query": "Chicken", "prior_context": "From Meghana"},
    )
    assert fake_graph.received_state is not None
    assert "From Meghana" in fake_graph.received_state["raw_query"]
    assert "Chicken" in fake_graph.received_state["raw_query"]
    events = _parse_sse_events(resp.text)
    assert events[-1][1]["result"]["clarification_needed"] is True
    assert "Half or Full" in events[-1][1]["result"]["clarification_question"]


def test_compare_partial_availability_variant_mismatch_missing_items_and_tie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(raw_query="Biryani", intent=QueryIntent.SPECIFIC_DISH)
    swiggy_avail = _make_quote(Platform.SWIGGY, final_total="350.00", variant="Half")
    zomato_auth = _make_quote(
        Platform.ZOMATO,
        PlatformQuoteStatus.AUTH_REQUIRED,
        status_reason="Session expired. Run `bhookh auth login zomato`.",
    )
    zomato_missing = _make_quote(
        Platform.ZOMATO,
        final_total="340.00",
        variant="Full",
        missing_items=["Raita"],
    )
    zomato_tie = _make_quote(Platform.ZOMATO, final_total="350.00", variant="Full")

    result = ComparisonResult(
        query=parsed,
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Partial Case",
                swiggy=swiggy_avail,
                zomato=zomato_auth,
                cheaper_platform=None,
                savings_inr=None,
            ),
            RestaurantComparison(
                canonical_restaurant_name="Missing Item Case",
                swiggy=swiggy_avail,
                zomato=zomato_missing,
                cheaper_platform=None,
                savings_inr=None,
                variant_mismatch_warnings=["Swiggy='Half' vs Zomato='Full'"],
            ),
            RestaurantComparison(
                canonical_restaurant_name="Tie Case",
                swiggy=swiggy_avail,
                zomato=zomato_tie,
                cheaper_platform=None,
                savings_inr=Decimal("0.00"),
            ),
        ],
        partial_availability_notices=["Zomato requires sign-in via `bhookh auth login zomato`."],
    )
    fake_graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"swiggy_node": {"swiggy_quote": swiggy_avail}},
            {"zomato_node": {"zomato_quote": zomato_auth}},
            {"synthesize": {"result": result}},
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: fake_graph,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post("/api/compare", json={"query": "Biryani"})
    events = _parse_sse_events(resp.text)
    payload = events[-1][1]["result"]
    assert payload["comparisons"][0]["zomato"]["status"] == "auth_required"
    assert "bhookh auth login zomato" in payload["comparisons"][0]["zomato"]["status_reason"]
    assert payload["comparisons"][1]["cheaper_platform"] is None
    assert payload["comparisons"][1]["variant_mismatch_warnings"] == [
        "Swiggy='Half' vs Zomato='Full'"
    ]
    assert payload["comparisons"][2]["savings_inr"] == "0.00"


def test_compare_runtime_error_emits_sanitized_error_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    fake_graph = _FakeGraph(
        [],
        error=RuntimeError("Boom with Bearer super-secret-oauth-token"),
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: fake_graph,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post("/api/compare", json={"query": "Biryani"})
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    assert events[-1][0] == "error"
    assert events[-1][1]["stage"] == "error"
    assert events[-1][1]["retryable"] is True
    assert "super-secret-oauth-token" not in resp.text


# ---------------------------------------------------------------------------
# US3: GET /api/status & POST /api/status/refresh (T020)
# ---------------------------------------------------------------------------


def test_status_lazy_loads_caches_and_refreshes_with_partial_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    loc = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="addr-1",
        label="Home",
        formatted_address="Prestige Shantiniketan",
        building_or_society="Prestige Shantiniketan",
        is_default=True,
    )
    fake_auth = _FakeAuthService(
        [
            [
                _make_auth_report(
                    Platform.SWIGGY,
                    AuthStatus.CONNECTED,
                    detail="Verified via `get_addresses`.",
                    addresses=[loc],
                ),
                _make_auth_report(
                    Platform.ZOMATO,
                    AuthStatus.NOT_CONFIGURED,
                    detail="Not authenticated yet.",
                ),
            ],
            [
                _make_auth_report(
                    Platform.SWIGGY,
                    AuthStatus.CONNECTED,
                    detail="Verified via `get_addresses`.",
                    addresses=[loc],
                ),
                _make_auth_report(
                    Platform.ZOMATO,
                    AuthStatus.UNREACHABLE,
                    detail="Rate limit reached (HTTP 429). Retry shortly.",
                ),
            ],
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.app.AuthService",
        lambda *, settings: fake_auth,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    first = client.get("/api/status")
    assert first.status_code == 200
    assert first.headers["cache-control"] == "no-store"
    first_json = first.json()
    assert fake_auth.calls == 1
    assert first_json["cached"] is False
    assert first_json["any_connected"] is True
    assert first_json["platforms"][0]["addresses"][0]["badge"] == loc.badge
    assert first_json["platforms"][0]["addresses"][0]["has_native_id"] is True
    assert first_json["platforms"][1]["login_command"] == "bhookh auth login zomato"
    assert "has_refresh_token" not in first.text
    assert "mcp_url" not in first.text

    second = client.get("/api/status")
    assert second.status_code == 200
    assert fake_auth.calls == 1
    assert second.json()["cached"] is True

    refreshed = client.post("/api/status/refresh")
    assert refreshed.status_code == 200
    assert refreshed.headers["cache-control"] == "no-store"
    ref_json = refreshed.json()
    assert fake_auth.calls == 2
    assert ref_json["cached"] is False
    assert ref_json["refresh_warning"] is not None
    assert "429" in ref_json["refresh_warning"]


def test_status_zero_authenticated_platforms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    fake_auth = _FakeAuthService(
        [
            [
                _make_auth_report(Platform.SWIGGY, AuthStatus.NOT_CONFIGURED),
                _make_auth_report(Platform.ZOMATO, AuthStatus.EXPIRED),
            ]
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.app.AuthService",
        lambda *, settings: fake_auth,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.get("/api/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["any_connected"] is False
    assert body["platforms"][0]["login_command"] == "bhookh auth login swiggy"
    assert body["platforms"][1]["login_command"] == "bhookh auth login zomato"


# ---------------------------------------------------------------------------
# US5: Static PWA asset routes, manifest & sw.js (T026)
# ---------------------------------------------------------------------------


def test_static_pwa_routes_headers_manifest_and_sw_rules() -> None:
    settings = BhookhSettings()
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    expected_routes = [
        ("/", "text/html", "no-cache"),
        ("/styles.css", "text/css", "public, max-age=3600"),
        ("/app.js", "text/javascript", "public, max-age=3600"),
        ("/manifest.webmanifest", "application/manifest+json", "public, max-age=3600"),
        ("/sw.js", "text/javascript", "no-cache"),
        ("/icons/icon-192.png", "image/png", "public, max-age=86400"),
        ("/icons/icon-512.png", "image/png", "public, max-age=86400"),
        ("/icons/apple-touch-icon.png", "image/png", "public, max-age=86400"),
    ]
    for path, content_type, cache_control in expected_routes:
        resp = client.get(path)
        assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"
        assert content_type in resp.headers["content-type"], path
        assert resp.headers["cache-control"] == cache_control, path

    manifest = client.get("/manifest.webmanifest").json()
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    assert manifest["name"]
    assert manifest["short_name"]
    assert len(manifest["icons"]) >= 2

    sw_text = client.get("/sw.js").text
    assert "/api/" in sw_text


# ---------------------------------------------------------------------------
# Spec 012: Swiggy cart_url SSE propagation (https://-only rule) (T005, T010)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_swiggy_url", "expected_swiggy_url"),
    [
        ("https://www.swiggy.com/checkout", "https://www.swiggy.com/checkout"),
        ("https://swiggy.onelink.me/abc123?pid=web", "https://swiggy.onelink.me/abc123?pid=web"),
        ("https://partner.example.com/cart?id=1", "https://partner.example.com/cart?id=1"),
        ("http://www.swiggy.com/checkout", None),
        ("swiggy://cart?id=123", None),
        ("zomato://cart?id=123", None),
        ("javascript:alert(1)", None),
        ("data:text/html,hi", None),
        ("", None),
    ],
)
def test_compare_sse_preserves_https_cart_urls_and_nulls_non_https(
    raw_swiggy_url: str,
    expected_swiggy_url: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    zomato_url = "https://www.zomato.com/cart"
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )
    swiggy = _make_quote(Platform.SWIGGY, final_total="365.50", cart_url=raw_swiggy_url)
    zomato = _make_quote(Platform.ZOMATO, final_total="380.25", cart_url=zomato_url)
    result = ComparisonResult(
        query=parsed,
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Meghana Foods",
                branch_locality="Indiranagar",
                swiggy=swiggy,
                zomato=zomato,
                cheaper_platform=Platform.SWIGGY,
                savings_inr=Decimal("14.75"),
            )
        ],
    )
    fake_graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"swiggy_node": {"swiggy_quote": swiggy}},
            {"zomato_node": {"zomato_quote": zomato}},
            {"synthesize": {"result": result}},
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: fake_graph,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post("/api/compare", json={"query": "Chicken Biryani from Meghana Foods"})
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    assert events[-1][0] == "result"
    comp = events[-1][1]["result"]["comparisons"][0]
    assert comp["swiggy"]["cart_url"] == expected_swiggy_url
    assert comp["zomato"]["cart_url"] == zomato_url


def test_compare_sse_handles_unavailable_missing_partial_and_multi_restaurant_cart_urls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()
    parsed = FoodQuery(raw_query="Biryani", intent=QueryIntent.CRAVING_DISCOVERY)
    swiggy_unavail = _make_quote(
        Platform.SWIGGY,
        PlatformQuoteStatus.CLOSED,
        cart_url="https://www.swiggy.com/checkout",
        status_reason="Closed for orders.",
    )
    zomato_avail = _make_quote(
        Platform.ZOMATO,
        final_total="380.00",
        cart_url="https://www.zomato.com/cart/r1",
    )
    swiggy_no_link = _make_quote(Platform.SWIGGY, final_total="350.00", cart_url=None)
    swiggy_partial = _make_quote(
        Platform.SWIGGY,
        final_total="310.00",
        missing_items=["Raita"],
        cart_url="https://swiggy.onelink.me/r3?cart=1",
    )
    zomato_r3 = _make_quote(
        Platform.ZOMATO,
        final_total="340.00",
        cart_url="https://zoma.to/cart/r3",
    )
    swiggy_r4 = _make_quote(
        Platform.SWIGGY,
        final_total="420.00",
        cart_url="https://partner.example.com/cart?id=restaurant-4",
    )
    zomato_r4 = _make_quote(
        Platform.ZOMATO,
        final_total="435.00",
        cart_url="https://www.zomato.com/cart/r4",
    )

    result = ComparisonResult(
        query=parsed,
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Closed Swiggy Place",
                swiggy=swiggy_unavail,
                zomato=zomato_avail,
            ),
            RestaurantComparison(
                canonical_restaurant_name="No Link Swiggy Place",
                swiggy=swiggy_no_link,
                zomato=zomato_avail,
            ),
            RestaurantComparison(
                canonical_restaurant_name="Partial Cart Place",
                swiggy=swiggy_partial,
                zomato=zomato_r3,
            ),
            RestaurantComparison(
                canonical_restaurant_name="Arbitrary HTTPS Place",
                swiggy=swiggy_r4,
                zomato=zomato_r4,
            ),
        ],
    )
    fake_graph = _FakeGraph(
        [
            {"parse_query": {"parsed_query": parsed}},
            {"synthesize": {"result": result}},
        ]
    )
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: fake_graph,
    )
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post("/api/compare", json={"query": "Biryani"})
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    comps = events[-1][1]["result"]["comparisons"]
    assert len(comps) == 4

    # (a) Unavailable Swiggy quote serializes cart_url as null; Zomato link preserved
    assert comps[0]["swiggy"]["status"] == "closed"
    assert comps[0]["swiggy"]["cart_url"] is None
    assert comps[0]["zomato"]["cart_url"] == "https://www.zomato.com/cart/r1"

    # (b) Available Swiggy quote without link serializes cart_url as null
    assert comps[1]["swiggy"]["status"] == "available"
    assert comps[1]["swiggy"]["cart_url"] is None

    # (c) Partial cart retains missing_items alongside valid https:// Swiggy link
    assert comps[2]["swiggy"]["missing_items"] == ["Raita"]
    assert comps[2]["swiggy"]["cart_url"] == "https://swiggy.onelink.me/r3?cart=1"
    assert comps[2]["zomato"]["cart_url"] == "https://zoma.to/cart/r3"

    # (d) Multi-restaurant links remain strictly isolated per card
    assert comps[3]["swiggy"]["cart_url"] == "https://partner.example.com/cart?id=restaurant-4"
    assert comps[3]["zomato"]["cart_url"] == "https://www.zomato.com/cart/r4"
