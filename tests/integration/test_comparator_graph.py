"""Integration tests for the LangGraph parallel fan-out/fan-in comparator workflow (US1-US4)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from bhookh.agent.graph import run_comparison
from bhookh.agent.nodes import (
    _SWIGGY_SYSTEM_PROMPT,
    _ZOMATO_SYSTEM_PROMPT,
    CravingCandidatesOutput,
    PlatformWorkerOutput,
    SinglePlatformQuoteOutput,
    _classify_platform_exception,
    _convert_worker_output,
    _run_live_platform_worker,
    build_compact_user_payload,
    build_default_model,
)
from bhookh.auth.models import DeliveryLocation, Platform
from bhookh.auth.provider import AuthRequiredError
from bhookh.config import BhookhSettings
from bhookh.mcp.client import CartSnapshot
from bhookh.models.comparison import (
    CouponApplied,
    FoodQuery,
    LandedCostBreakdown,
    MatchedItemLine,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryConstraints,
    QueryIntent,
    RequestedItem,
    ResolvedAddress,
)


def _quote(
    platform: Platform,
    restaurant: str,
    final_payable: str,
    *,
    item_name: str = "Chicken Biryani",
    quantity: int = 1,
    variant: str | None = "Full",
    is_veg: bool = False,
    missing_items: list[str] | None = None,
    coupon_code: str | None = "BHOOKH50",
    discount: str = "50.00",
    eta: str = "25-30 mins",
    rating: float = 4.4,
    cart_url: str | None = None,
) -> PlatformQuote:
    return PlatformQuote(
        platform=platform,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name=restaurant,
        branch_locality="Koramangala",
        rating=rating,
        distance_km=2.4,
        eta_minutes=eta,
        items=[
            MatchedItemLine(
                requested_name=item_name,
                platform_item_name=item_name,
                quantity=quantity,
                unit_price_inr=Decimal("320.00"),
                variant=variant,
                is_veg=is_veg,
            )
        ],
        missing_items=missing_items or [],
        cost=LandedCostBreakdown(
            item_subtotal_inr=Decimal("320.00"),
            packaging_fee_inr=Decimal("20.00"),
            delivery_fee_inr=Decimal("30.00"),
            platform_fee_inr=Decimal("10.00"),
            taxes_gst_inr=Decimal("18.00"),
            coupon=CouponApplied(code=coupon_code, discount_inr=Decimal(discount))
            if coupon_code
            else None,
            final_payable_inr=Decimal(final_payable),
        ),
        cart_url=cart_url,
    )


def _resolved(
    platform: Platform,
    address_id: str = "addr-1",
    label: str = "Home",
    display_name: str | None = None,
    badge: str = "home-4k",
    *,
    used_default: bool = False,
    warning: str | None = None,
) -> ResolvedAddress:
    return ResolvedAddress(
        platform=platform,
        address_id=address_id,
        badge=badge,
        label=label,
        display_name=display_name or label,
        used_default=used_default,
        warning=warning,
    )


def _test_settings() -> BhookhSettings:
    return BhookhSettings(model="google_genai:gemini-2.5-flash", google_api_key="test")


def _fake_parser_model(parsed: FoodQuery) -> MagicMock:
    structured = MagicMock()
    structured.ainvoke = AsyncMock(return_value=parsed)
    model = MagicMock()
    model.with_structured_output = MagicMock(return_value=structured)
    return model


@pytest.mark.asyncio
async def test_us1_specific_dish_comparison_parallel_fanout() -> None:
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani", quantity=1)],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                resolved_address=_resolved(Platform.SWIGGY, label=address_hint or "Home"),
                primary_quote=_quote(Platform.SWIGGY, "Meghana Foods - Koramangala", "348.00"),
            )
        return PlatformWorkerOutput(
            resolved_address=_resolved(Platform.ZOMATO, label=address_hint or "Home"),
            primary_quote=_quote(Platform.ZOMATO, "Meghana Foods", "372.00"),
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "Chicken Biryani from Meghana Foods",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    assert res.read_only_refusal is None
    assert res.resolved_addresses[Platform.SWIGGY].display_name == "Home"
    assert res.resolved_addresses[Platform.ZOMATO].display_name == "Home"
    assert len(res.comparisons) == 1
    comp = res.comparisons[0]
    assert comp.cheaper_platform is Platform.SWIGGY
    assert comp.savings_inr == Decimal("24.00")
    assert comp.swiggy.cost is not None
    assert comp.swiggy.cost.final_payable_inr == Decimal("348.00")
    assert comp.zomato.cost is not None
    assert comp.zomato.cost.final_payable_inr == Decimal("372.00")
    assert "read-only" in res.disclaimer.lower()


@pytest.mark.asyncio
async def test_us1_order_attempt_short_circuits_without_calling_platforms() -> None:
    settings = _test_settings()
    called = False

    async def should_not_be_called(**kwargs: object) -> PlatformWorkerOutput:
        nonlocal called
        called = True
        raise AssertionError("Platform worker must never run on ORDER_ATTEMPT")

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=MagicMock()),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=should_not_be_called),
    ):
        res = await run_comparison(
            "Order the Chicken Biryani from Meghana Foods on Swiggy now",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    assert called is False
    assert res.query.intent is QueryIntent.ORDER_ATTEMPT
    assert res.read_only_refusal is not None
    assert "read-only" in res.read_only_refusal.lower()
    assert res.comparisons == []


@pytest.mark.asyncio
async def test_us2_craving_discovery_filters_budget_dietary_and_labels_single_platform() -> None:
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="spicy veg Hyderabadi biryani under 350",
        intent=QueryIntent.CRAVING_DISCOVERY,
        items=[RequestedItem(name="Hyderabadi Biryani")],
        constraints=QueryConstraints(
            max_budget_inr=Decimal("350.00"),
            dietary="veg",
            cuisine="Hyderabadi",
        ),
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                primary_quote=None,
                candidates=[
                    _quote(
                        Platform.SWIGGY,
                        "Paradise Biryani",
                        "310.00",
                        item_name="Veg Biryani",
                        is_veg=True,
                    ),
                    _quote(
                        Platform.SWIGGY,
                        "Expensive Place",
                        "480.00",
                        item_name="Veg Biryani",
                        is_veg=True,
                    ),
                    _quote(
                        Platform.SWIGGY,
                        "Swiggy Exclusive",
                        "295.00",
                        item_name="Veg Biryani",
                        is_veg=True,
                    ),
                ],
            )
        return PlatformWorkerOutput(
            primary_quote=None,
            candidates=[
                _quote(
                    Platform.ZOMATO,
                    "Paradise Biryani - Koramangala",
                    "335.00",
                    item_name="Veg Biryani",
                    is_veg=True,
                ),
                _quote(
                    Platform.ZOMATO,
                    "NonVeg Spot",
                    "280.00",
                    item_name="Chicken Biryani",
                    is_veg=False,
                ),
            ],
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "spicy veg Hyderabadi biryani under 350",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    # Paradise Biryani (cross-platform match) ranked first, then Swiggy Exclusive (single-platform)
    # Expensive Place (>350) and NonVeg Spot (non-veg) filtered out
    assert len(res.comparisons) == 2
    assert res.comparisons[0].canonical_restaurant_name == "Paradise Biryani"
    assert res.comparisons[0].cheaper_platform is Platform.SWIGGY
    assert res.comparisons[0].savings_inr == Decimal("25.00")

    assert res.comparisons[1].canonical_restaurant_name == "Swiggy Exclusive"
    assert res.comparisons[1].zomato.status is PlatformQuoteStatus.NOT_LISTED


@pytest.mark.asyncio
async def test_us2_ambiguous_craving_triggers_clarification() -> None:
    settings = _test_settings()
    parsed = FoodQuery(raw_query="something good", intent=QueryIntent.CRAVING_DISCOVERY)

    async def empty_worker(**kwargs: object) -> PlatformWorkerOutput:
        return PlatformWorkerOutput(candidates=[])

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=empty_worker),
    ):
        res = await run_comparison(
            "something good",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )
    assert res.clarification_needed is True
    assert res.clarification_question is not None


@pytest.mark.asyncio
async def test_us3_multi_item_meal_and_stockout_highlighting() -> None:
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="1 Butter Chicken, 2 Garlic Naan, 1 Gulab Jamun from Punjab Grill",
        intent=QueryIntent.MULTI_ITEM_MEAL,
        restaurant_name="Punjab Grill",
        items=[
            RequestedItem(name="Butter Chicken", quantity=1),
            RequestedItem(name="Garlic Naan", quantity=2),
            RequestedItem(name="Gulab Jamun", quantity=1),
        ],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                primary_quote=_quote(
                    Platform.SWIGGY,
                    "Punjab Grill",
                    "820.00",
                    coupon_code="FEAST150",
                    discount="150.00",
                )
            )
        return PlatformWorkerOutput(
            primary_quote=_quote(
                Platform.ZOMATO,
                "Punjab Grill",
                "710.00",
                missing_items=["Gulab Jamun"],
            )
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "1 Butter Chicken, 2 Garlic Naan, 1 Gulab Jamun from Punjab Grill",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )
    comp = res.comparisons[0]
    assert comp.cheaper_platform is None
    assert comp.zomato.missing_items == ["Gulab Jamun"]
    assert any("Gulab Jamun" in notice for notice in res.partial_availability_notices)


@pytest.mark.asyncio
async def test_us4_auth_required_degrades_gracefully_and_preserves_healthy_platform() -> None:
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="Burgers from Truffles",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Truffles",
        items=[RequestedItem(name="All American Cheese Burger")],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                resolved_address=_resolved(Platform.SWIGGY, label=address_hint or "Home"),
                primary_quote=_quote(Platform.SWIGGY, "Truffles", "315.00"),
            )
        raise AuthRequiredError("Zomato session expired")

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "Burgers from Truffles",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override="Work",
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    assert res.resolved_addresses[Platform.SWIGGY].display_name == "Work"
    comp = res.comparisons[0]
    assert comp.swiggy.status is PlatformQuoteStatus.AVAILABLE
    assert comp.swiggy.cost is not None
    assert comp.swiggy.cost.final_payable_inr == Decimal("315.00")
    assert comp.zomato.status is PlatformQuoteStatus.AUTH_REQUIRED
    assert any("bhookh auth login zomato" in n for n in res.partial_availability_notices)


@pytest.mark.asyncio
async def test_us4_ambiguous_address_returns_clarification_question() -> None:
    settings = _test_settings()
    cand1 = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="sw-1",
        label="Friends and Family",
        building_or_society="Lodha Belmondo",
    )
    cand2 = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="sw-2",
        label="Friends and Family",
        building_or_society="Prestige Shantiniketan",
    )
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                ambiguous_addresses=[cand1, cand2],
                address_clarification=(
                    "Multiple saved addresses match 'Friends and Family': "
                    "Friends and Family — Lodha Belmondo, Friends and Family — Prestige Shantiniketan."
                ),
            )
        return PlatformWorkerOutput(
            resolved_address=_resolved(
                Platform.ZOMATO,
                address_id="zm-1",
                label="Home",
                display_name="Home — Lodha Belmondo",
                badge="belmondo-7m",
            ),
            primary_quote=_quote(Platform.ZOMATO, "Meghana Foods", "350.00"),
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "Chicken Biryani from Meghana Foods",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override="Friends and Family",
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    assert res.clarification_needed is True
    assert res.clarification_question is not None
    assert "Lodha Belmondo" in res.clarification_question
    assert "Prestige Shantiniketan" in res.clarification_question
    assert [c.address_id for c in res.ambiguous_addresses[Platform.SWIGGY]] == ["sw-1", "sw-2"]
    assert res.comparisons == []


@pytest.mark.asyncio
async def test_us4_per_platform_resolved_addresses_tracked_separately() -> None:
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                resolved_address=_resolved(
                    Platform.SWIGGY,
                    address_id="sw-1",
                    label="Home",
                    display_name="Home — Lodha Belmondo",
                    badge="belmondo-4k",
                ),
                primary_quote=_quote(Platform.SWIGGY, "Meghana Foods", "340.00"),
            )
        return PlatformWorkerOutput(
            resolved_address=_resolved(
                Platform.ZOMATO,
                address_id="zm-1",
                label="Other",
                display_name="Other — Lodha Belmondo",
                badge="belmondo-7m",
            ),
            primary_quote=_quote(Platform.ZOMATO, "Meghana Foods", "360.00"),
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "Chicken Biryani from Meghana Foods",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override="Lodha Belmondo",
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    assert res.resolved_addresses[Platform.SWIGGY].display_name == "Home — Lodha Belmondo"
    assert res.resolved_addresses[Platform.ZOMATO].display_name == "Other — Lodha Belmondo"
    assert res.comparisons[0].cheaper_platform is Platform.SWIGGY


def test_classify_platform_exception_unwraps_nested_exception_groups() -> None:
    auth_group = ExceptionGroup(
        "unhandled errors in a TaskGroup (1 sub-exception)",
        [
            ExceptionGroup(
                "nested TaskGroup",
                [AuthRequiredError("Not authenticated with swiggy")],
            )
        ],
    )
    auth_quote = _classify_platform_exception(Platform.SWIGGY, auth_group)
    assert auth_quote.status is PlatformQuoteStatus.AUTH_REQUIRED
    assert auth_quote.status_reason is not None
    assert "bhookh auth login swiggy" in auth_quote.status_reason
    assert "TaskGroup" not in auth_quote.status_reason

    req = httpx.Request("POST", "https://mcp.swiggy.com/food")
    resp = httpx.Response(401, request=req)
    http_401_group = BaseExceptionGroup(
        "unhandled errors in a TaskGroup (1 sub-exception)",
        [httpx.HTTPStatusError("Unauthorized", request=req, response=resp)],
    )
    http_401_quote = _classify_platform_exception(Platform.SWIGGY, http_401_group)
    assert http_401_quote.status is PlatformQuoteStatus.AUTH_REQUIRED
    assert http_401_quote.status_reason is not None
    assert "401" in http_401_quote.status_reason
    assert "TaskGroup" not in http_401_quote.status_reason

    root_err_group = ExceptionGroup(
        "unhandled errors in a TaskGroup (1 sub-exception)",
        [ValueError("upstream menu endpoint returned 503")],
    )
    err_quote = _classify_platform_exception(Platform.SWIGGY, root_err_group)
    assert err_quote.status is PlatformQuoteStatus.PLATFORM_ERROR
    assert err_quote.status_reason is not None
    assert "upstream menu endpoint returned 503" in err_quote.status_reason
    assert "TaskGroup" not in err_quote.status_reason


@pytest.mark.asyncio
async def test_us4_taskgroup_exception_group_surfaces_root_cause_in_graph() -> None:
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="I want to eat a BMT from Subway",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Subway",
        items=[RequestedItem(name="BMT")],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            raise ExceptionGroup(
                "unhandled errors in a TaskGroup (1 sub-exception)",
                [RuntimeError("Swiggy MCP connection reset")],
            )
        return PlatformWorkerOutput(
            resolved_address=_resolved(Platform.ZOMATO),
            primary_quote=_quote(Platform.ZOMATO, "Subway", "310.00", item_name="Italian BMT"),
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "I want to eat a BMT from Subway",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    comp = res.comparisons[0]
    assert comp.zomato.status is PlatformQuoteStatus.AVAILABLE
    assert comp.swiggy.status is PlatformQuoteStatus.PLATFORM_ERROR
    assert comp.swiggy.status_reason is not None
    assert "Swiggy MCP connection reset" in comp.swiggy.status_reason
    assert "TaskGroup" not in comp.swiggy.status_reason


@pytest.mark.asyncio
async def test_cart_urls_propagate_for_both_platforms_in_specific_dish_comparison() -> None:
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani", quantity=1)],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                resolved_address=_resolved(Platform.SWIGGY),
                primary_quote=_quote(
                    Platform.SWIGGY,
                    "Meghana Foods",
                    "348.00",
                    cart_url="https://www.swiggy.com/checkout",
                ),
            )
        return PlatformWorkerOutput(
            resolved_address=_resolved(Platform.ZOMATO),
            primary_quote=_quote(
                Platform.ZOMATO,
                "Meghana Foods",
                "372.00",
                cart_url="https://www.zomato.com/cart",
            ),
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "Chicken Biryani from Meghana Foods",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    comp = res.comparisons[0]
    assert comp.swiggy.cart_url == "https://www.swiggy.com/checkout"
    assert comp.zomato.cart_url == "https://www.zomato.com/cart"


@pytest.mark.asyncio
async def test_cart_urls_handle_single_platform_and_craving_discovery_gracefully() -> None:
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="biryani",
        intent=QueryIntent.CRAVING_DISCOVERY,
        items=[RequestedItem(name="Biryani")],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                candidates=[
                    _quote(
                        Platform.SWIGGY,
                        "Paradise Biryani",
                        "310.00",
                        cart_url="https://www.swiggy.com/checkout",
                    ),
                    _quote(
                        Platform.SWIGGY,
                        "Swiggy Only Spot",
                        "295.00",
                        cart_url="https://www.swiggy.com/checkout?r=only",
                    ),
                ]
            )
        return PlatformWorkerOutput(
            candidates=[
                _quote(
                    Platform.ZOMATO,
                    "Paradise Biryani",
                    "335.00",
                    cart_url="https://www.zomato.com/cart",
                )
            ]
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "biryani",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    assert len(res.comparisons) == 2
    assert res.comparisons[0].swiggy.cart_url == "https://www.swiggy.com/checkout"
    assert res.comparisons[0].zomato.cart_url == "https://www.zomato.com/cart"
    assert res.comparisons[1].swiggy.cart_url == "https://www.swiggy.com/checkout?r=only"
    assert res.comparisons[1].zomato.status is PlatformQuoteStatus.NOT_LISTED
    assert res.comparisons[1].zomato.cart_url is None


@pytest.mark.asyncio
async def test_wrapped_http_429_rate_limit_isolates_fault_and_surfaces_clear_message() -> None:
    req = httpx.Request("POST", "https://mcp.swiggy.com/food")
    resp = httpx.Response(429, request=req)
    rate_limit_group = ExceptionGroup(
        "unhandled errors in a TaskGroup (1 sub-exception)",
        [httpx.HTTPStatusError("429 Too Many Requests", request=req, response=resp)],
    )

    quote = _classify_platform_exception(Platform.SWIGGY, rate_limit_group)
    assert quote.status is PlatformQuoteStatus.PLATFORM_ERROR
    assert quote.status_reason is not None
    assert "429" in quote.status_reason
    assert "Rate limited" in quote.status_reason
    assert "TaskGroup" not in quote.status_reason

    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        if platform is Platform.SWIGGY:
            raise rate_limit_group
        return PlatformWorkerOutput(
            resolved_address=_resolved(Platform.ZOMATO),
            primary_quote=_quote(Platform.ZOMATO, "Meghana Foods", "350.00"),
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "Chicken Biryani from Meghana Foods",
            swiggy_address_id=None,
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    comp = res.comparisons[0]
    assert comp.zomato.status is PlatformQuoteStatus.AVAILABLE
    assert comp.swiggy.status is PlatformQuoteStatus.PLATFORM_ERROR
    assert any(
        "429" in notice and "Rate limited" in notice for notice in res.partial_availability_notices
    )
    assert all("TaskGroup" not in notice for notice in res.partial_availability_notices)


def test_static_platform_prompts_are_isolated_and_cover_required_rules() -> None:
    assert "{address_label}" not in _SWIGGY_SYSTEM_PROMPT
    assert "{platform_name}" not in _SWIGGY_SYSTEM_PROMPT
    assert "{address_label}" not in _ZOMATO_SYSTEM_PROMPT
    assert "{platform_name}" not in _ZOMATO_SYSTEM_PROMPT

    # Swiggy-specific rules
    assert "Swiggy Food" in _SWIGGY_SYSTEM_PROMPT
    assert "search_restaurants" in _SWIGGY_SYSTEM_PROMPT
    assert "before reporting `not_listed`" in _SWIGGY_SYSTEM_PROMPT
    assert "addressId" in _SWIGGY_SYSTEM_PROMPT
    assert "UUID" in _SWIGGY_SYSTEM_PROMPT
    assert "get_food_cart" in _SWIGGY_SYSTEM_PROMPT
    assert "[REQUIRED]" in _SWIGGY_SYSTEM_PROMPT
    assert "INVALID_ADDON" in _SWIGGY_SYSTEM_PROMPT
    assert "inStock" in _SWIGGY_SYSTEM_PROMPT
    assert "platform_error" in _SWIGGY_SYSTEM_PROMPT
    assert "out_of_stock" in _SWIGGY_SYSTEM_PROMPT
    assert "cart_url" in _SWIGGY_SYSTEM_PROMPT
    assert "Zomato" not in _SWIGGY_SYSTEM_PROMPT
    assert "create_cart" not in _SWIGGY_SYSTEM_PROMPT
    assert "total_amount" not in _SWIGGY_SYSTEM_PROMPT

    # Zomato-specific rules
    assert "Zomato" in _ZOMATO_SYSTEM_PROMPT
    assert "get_restaurants_for_keyword" in _ZOMATO_SYSTEM_PROMPT
    assert "before reporting `not_listed`" in _ZOMATO_SYSTEM_PROMPT
    assert "total_amount" in _ZOMATO_SYSTEM_PROMPT
    assert "create_cart" in _ZOMATO_SYSTEM_PROMPT
    assert "cart_url" in _ZOMATO_SYSTEM_PROMPT
    assert "[REQUIRED]" in _ZOMATO_SYSTEM_PROMPT
    assert "INVALID_ADDON" in _ZOMATO_SYSTEM_PROMPT
    assert "inStock" in _ZOMATO_SYSTEM_PROMPT
    assert "platform_error" in _ZOMATO_SYSTEM_PROMPT
    assert "out_of_stock" in _ZOMATO_SYSTEM_PROMPT
    assert "Swiggy" not in _ZOMATO_SYSTEM_PROMPT
    assert "get_food_cart" not in _ZOMATO_SYSTEM_PROMPT
    assert "addressId" not in _ZOMATO_SYSTEM_PROMPT


def test_build_compact_user_payload_excludes_defaults_and_preserves_raw_query() -> None:
    import json

    query = FoodQuery(
        raw_query="I want BMT from Subway ₹300",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Subway",
        items=[RequestedItem(name="BMT", quantity=1)],
    )
    loc = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="addr-123",
        label="Home",
        formatted_address="123 MG Road, Indiranagar, Bengaluru",
        building_or_society="Prestige Shantiniketan",
        is_default=True,
    )

    payload_str = build_compact_user_payload(query, loc)

    # Must be compact JSON (no pretty-print newlines or indentation) and keep UTF-8 chars
    assert "\n" not in payload_str
    assert ": " not in payload_str
    assert "₹300" in payload_str

    parsed = json.loads(payload_str)
    assert parsed["query"]["raw_query"] == "I want BMT from Subway ₹300"
    assert parsed["query"]["intent"] == "specific_dish"
    assert parsed["query"]["restaurant_name"] == "Subway"
    # Defaults and None values are excluded
    assert "address_hint" not in parsed["query"]
    assert "constraints" not in parsed["query"]
    assert parsed["query"]["items"] == [{"name": "BMT"}]
    # Minimal selected_address
    assert parsed["selected_address"] == {
        "address_id": "addr-123",
        "label": loc.display_name,
    }


def test_slim_worker_output_schemas_convert_to_platform_worker_output() -> None:
    assert "resolved_address_label" not in SinglePlatformQuoteOutput.model_fields
    assert "address_clarification" not in SinglePlatformQuoteOutput.model_fields
    assert "candidates" not in SinglePlatformQuoteOutput.model_fields

    assert "resolved_address_label" not in CravingCandidatesOutput.model_fields
    assert "address_clarification" not in CravingCandidatesOutput.model_fields
    assert "primary_quote" not in CravingCandidatesOutput.model_fields

    quote = _quote(Platform.SWIGGY, "Subway", "289.00", item_name="Italian BMT")
    sw_addr = _resolved(
        Platform.SWIGGY,
        address_id="sw-1",
        label="Home",
        display_name="Home — Indiranagar",
        badge="indiranagar-4k",
    )
    single = SinglePlatformQuoteOutput(quote=quote)
    single_out = _convert_worker_output(single, sw_addr)
    assert isinstance(single_out, PlatformWorkerOutput)
    assert single_out.resolved_address == sw_addr
    assert single_out.primary_quote == quote
    assert single_out.candidates == []

    work_addr = _resolved(Platform.SWIGGY, address_id="sw-2", label="Work", badge="work-7m")
    craving = CravingCandidatesOutput(candidates=[quote])
    craving_out = _convert_worker_output(craving, work_addr)
    assert isinstance(craving_out, PlatformWorkerOutput)
    assert craving_out.resolved_address == work_addr
    assert craving_out.primary_quote is None
    assert craving_out.candidates == [quote]


def test_build_default_model_omits_temperature() -> None:
    fake_model = MagicMock()
    settings_with_key = BhookhSettings(model="google_genai:gemini-2.5-flash", google_api_key="test")
    with patch("bhookh.agent.nodes.init_chat_model", return_value=fake_model) as mock_init:
        model = build_default_model(
            model_name=settings_with_key.model,
            settings=settings_with_key,
        )
    assert model is fake_model
    mock_init.assert_called_once_with(
        "google_genai:gemini-2.5-flash",
        api_key="test",
    )

    settings_no_key = BhookhSettings(model="openai:gpt-4o-mini", openai_api_key=None)
    with patch("bhookh.agent.nodes.init_chat_model", return_value=fake_model) as mock_init:
        model = build_default_model(
            model_name=settings_no_key.model,
            settings=settings_no_key,
        )
    assert model is fake_model
    mock_init.assert_called_once_with("openai:gpt-4o-mini")


def test_build_default_model_override_omits_temperature_and_resolves_provider_key() -> None:
    fake_model = MagicMock()
    settings = BhookhSettings(
        model="google_genai:gemini-2.5-flash",
        google_api_key="google-key",
        openai_api_key="openai-key",
        anthropic_api_key=None,
    )

    with patch("bhookh.agent.nodes.init_chat_model", return_value=fake_model) as mock_init:
        model = build_default_model(model_name="openai:gpt-5", settings=settings)
    assert model is fake_model
    mock_init.assert_called_once_with("openai:gpt-5", api_key="openai-key")
    assert "temperature" not in mock_init.call_args.kwargs

    with patch("bhookh.agent.nodes.init_chat_model", return_value=fake_model) as mock_init:
        model = build_default_model(
            model_name="anthropic:claude-sonnet-4-20250514",
            settings=settings,
        )
    assert model is fake_model
    mock_init.assert_called_once_with("anthropic:claude-sonnet-4-20250514")
    assert "temperature" not in mock_init.call_args.kwargs
    assert "api_key" not in mock_init.call_args.kwargs


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("platform", "status", "raw_cart_url", "cart_id", "expected_cart_url"),
    [
        (
            Platform.SWIGGY,
            PlatformQuoteStatus.AVAILABLE,
            None,
            "1073673778",
            "https://www.swiggy.com/checkout",
        ),
        (
            Platform.SWIGGY,
            PlatformQuoteStatus.AVAILABLE,
            "https://www.swiggy.com/custom-cart",
            "1073673778",
            "https://www.swiggy.com/custom-cart",
        ),
        (
            Platform.SWIGGY,
            PlatformQuoteStatus.CLOSED,
            None,
            "1073673778",
            None,
        ),
        (
            Platform.SWIGGY,
            PlatformQuoteStatus.OUT_OF_STOCK,
            None,
            "1073673778",
            None,
        ),
        (
            Platform.SWIGGY,
            PlatformQuoteStatus.PLATFORM_ERROR,
            None,
            "1073673778",
            None,
        ),
        (
            Platform.SWIGGY,
            PlatformQuoteStatus.AVAILABLE,
            None,
            None,
            None,
        ),
        (
            Platform.SWIGGY,
            PlatformQuoteStatus.AVAILABLE,
            None,
            "   ",
            None,
        ),
        (
            Platform.ZOMATO,
            PlatformQuoteStatus.AVAILABLE,
            None,
            "1073673778",
            None,
        ),
    ],
)
async def test_run_live_platform_worker_applies_deterministic_swiggy_checkout_fallback(
    platform: Platform,
    status: PlatformQuoteStatus,
    raw_cart_url: str | None,
    cart_id: str | None,
    expected_cart_url: str | None,
) -> None:
    @asynccontextmanager
    async def _fake_session(_platform: Platform, settings: BhookhSettings):
        del settings
        yield MagicMock()

    loc = DeliveryLocation(
        platform=platform,
        address_id="addr-1",
        label="Home",
        is_default=True,
    )
    query = FoodQuery(
        raw_query="Margarita pizza from Grove Pizza",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Grove Pizza",
        items=[RequestedItem(name="Margarita pizza")],
    )
    quote = (
        _quote(platform, "Grove Pizzeria", "460.00", cart_url=raw_cart_url)
        if status is PlatformQuoteStatus.AVAILABLE
        else PlatformQuote(platform=platform, status=status, restaurant_name="Grove Pizzeria")
    )

    async def _fake_load_tools(
        _platform: Platform,
        _session: object,
        cart_snapshot: CartSnapshot,
    ) -> list[object]:
        cart_snapshot.cart_id = cart_id
        return []

    fake_agent = MagicMock()
    fake_agent.ainvoke = AsyncMock(
        return_value={"structured_response": SinglePlatformQuoteOutput(quote=quote)}
    )

    with (
        patch("bhookh.agent.nodes.open_platform_mcp_session", side_effect=_fake_session),
        patch("bhookh.agent.nodes._fetch_saved_locations", new=AsyncMock(return_value=[loc])),
        patch("bhookh.agent.nodes.load_filtered_platform_tools", side_effect=_fake_load_tools),
        patch("bhookh.agent.nodes.create_agent", return_value=fake_agent),
    ):
        worker_out = await _run_live_platform_worker(
            platform=platform,
            platform_name=platform.value.title(),
            parsed_query=query,
            explicit_address_id=None,
            address_hint="Home",
            llm=MagicMock(),
            settings=_test_settings(),
        )

    assert worker_out.primary_quote is not None
    assert worker_out.primary_quote.cart_url == expected_cart_url


@pytest.mark.asyncio
async def test_per_platform_address_ids_precedence_and_partial_selection() -> None:
    """Explicit per-platform IDs, custom hint override, in-query hint, and partial selection follow strict precedence."""
    settings = _test_settings()
    seen: dict[Platform, tuple[str | None, str | None]] = {}
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods to InQueryHint",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
        address_hint="InQueryHint",
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        del platform_name, parsed_query, llm, settings
        seen[platform] = (explicit_address_id, address_hint)
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                resolved_address=_resolved(
                    Platform.SWIGGY,
                    address_id=explicit_address_id or "sw-def",
                    label="Home",
                    display_name="Home — Prestige Shantiniketan",
                    badge="shantiniketan-4k",
                    used_default=explicit_address_id is None,
                ),
                primary_quote=_quote(Platform.SWIGGY, "Meghana Foods", "340.00"),
            )
        return PlatformWorkerOutput(
            resolved_address=_resolved(
                Platform.ZOMATO,
                address_id=explicit_address_id or "zm-def",
                label="Work",
                display_name="Work — Embassy TechVillage",
                badge="techvillage-7m",
                used_default=explicit_address_id is None,
            ),
            primary_quote=_quote(Platform.ZOMATO, "Meghana Foods", "360.00"),
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        # Partial selection: Swiggy explicit ID, Zomato None, no custom hint -> Zomato gets in-query hint
        res = await run_comparison(
            "Chicken Biryani from Meghana Foods to InQueryHint",
            swiggy_address_id="sw-explicit-1",
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )
    assert seen[Platform.SWIGGY] == ("sw-explicit-1", "InQueryHint")
    assert seen[Platform.ZOMATO] == (None, "InQueryHint")
    assert res.resolved_addresses[Platform.SWIGGY].address_id == "sw-explicit-1"
    assert res.resolved_addresses[Platform.SWIGGY].used_default is False
    assert res.resolved_addresses[Platform.ZOMATO].used_default is True

    # Custom hint override beats in-query hint
    seen.clear()
    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        await run_comparison(
            "Chicken Biryani from Meghana Foods to InQueryHint",
            swiggy_address_id="sw-explicit-1",
            zomato_address_id="zm-explicit-2",
            address_hint_override="CustomHint",
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )
    assert seen[Platform.SWIGGY] == ("sw-explicit-1", "CustomHint")
    assert seen[Platform.ZOMATO] == ("zm-explicit-2", "CustomHint")


@pytest.mark.asyncio
async def test_live_worker_stale_explicit_id_fails_fast_and_preserves_fallback_warning() -> None:
    """Live worker fails fast on stale explicit ID and surfaces hint fallback warning on ResolvedAddress."""
    settings = _test_settings()

    @asynccontextmanager
    async def _fake_session(_platform: Platform, settings: BhookhSettings):
        del settings
        yield MagicMock()

    loc_default = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="sw-live-1",
        label="Home",
        formatted_address="Flat 404, Prestige Shantiniketan, Whitefield",
        building_or_society="Prestige Shantiniketan",
        is_default=True,
    )
    query = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )

    # 1. Stale explicit ID -> address_clarification without invoking LLM agent
    mock_create_agent = MagicMock()
    with (
        patch("bhookh.agent.nodes.open_platform_mcp_session", side_effect=_fake_session),
        patch(
            "bhookh.agent.nodes._fetch_saved_locations",
            new=AsyncMock(return_value=[loc_default]),
        ),
        patch("bhookh.agent.nodes.create_agent", mock_create_agent),
    ):
        stale_out = await _run_live_platform_worker(
            platform=Platform.SWIGGY,
            platform_name="Swiggy Food",
            parsed_query=query,
            explicit_address_id="deleted-id-999",
            address_hint="Home",
            llm=MagicMock(),
            settings=settings,
        )

    assert stale_out.address_clarification is not None
    assert "deleted-id-999" in stale_out.address_clarification
    assert stale_out.resolved_address is None
    assert stale_out.primary_quote is None
    mock_create_agent.assert_not_called()

    # 2. Unmatched hint falls back to default and preserves warning on ResolvedAddress
    quote = _quote(Platform.SWIGGY, "Meghana Foods", "348.00")
    fake_agent = MagicMock()
    fake_agent.ainvoke = AsyncMock(
        return_value={"structured_response": SinglePlatformQuoteOutput(quote=quote)}
    )
    with (
        patch("bhookh.agent.nodes.open_platform_mcp_session", side_effect=_fake_session),
        patch(
            "bhookh.agent.nodes._fetch_saved_locations",
            new=AsyncMock(return_value=[loc_default]),
        ),
        patch("bhookh.agent.nodes.load_filtered_platform_tools", new=AsyncMock(return_value=[])),
        patch("bhookh.agent.nodes.create_agent", return_value=fake_agent),
    ):
        fallback_out = await _run_live_platform_worker(
            platform=Platform.SWIGGY,
            platform_name="Swiggy Food",
            parsed_query=query,
            explicit_address_id=None,
            address_hint="Nonexistent Villa",
            llm=MagicMock(),
            settings=settings,
        )

    assert fallback_out.resolved_address is not None
    assert fallback_out.resolved_address.used_default is True
    assert fallback_out.resolved_address.warning is not None
    assert "Nonexistent Villa" in fallback_out.resolved_address.warning
    assert loc_default.badge in fallback_out.resolved_address.warning


@pytest.mark.asyncio
async def test_stale_explicit_id_preserves_healthy_sibling_quote_in_graph() -> None:
    """Stale explicit ID on one platform surfaces clarification while preserving the sibling's quote."""
    settings = _test_settings()
    parsed = FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani")],
    )

    async def _worker(
        *,
        platform: Platform,
        platform_name: str,
        parsed_query: FoodQuery,
        address_hint: str | None,
        llm: object,
        settings: BhookhSettings,
        explicit_address_id: str | None = None,
    ) -> PlatformWorkerOutput:
        del platform_name, parsed_query, address_hint, llm, settings
        if platform is Platform.SWIGGY:
            return PlatformWorkerOutput(
                ambiguous_addresses=[],
                address_clarification=(
                    f"Saved Swiggy Food address '{explicit_address_id}' no longer exists — please reselect."
                ),
                primary_quote=None,
                candidates=[],
            )
        return PlatformWorkerOutput(
            resolved_address=_resolved(
                Platform.ZOMATO,
                address_id="zm-101",
                label="Home",
                display_name="Home — Lodha Belmondo",
                badge="belmondo-7m",
                used_default=True,
            ),
            primary_quote=_quote(Platform.ZOMATO, "Meghana Foods", "350.00"),
        )

    with (
        patch("bhookh.agent.nodes.build_default_model", return_value=_fake_parser_model(parsed)),
        patch("bhookh.agent.nodes._run_live_platform_worker", side_effect=_worker),
    ):
        res = await run_comparison(
            "Chicken Biryani from Meghana Foods",
            swiggy_address_id="deleted-999",
            zomato_address_id=None,
            address_hint_override=None,
            model_name=settings.model,
            settings=settings,
            entrypoint="cli",
            thread_id=None,
        )

    assert res.clarification_needed is True
    assert res.clarification_question is not None
    assert "Swiggy Food:" in res.clarification_question
    assert "deleted-999" in res.clarification_question
    assert res.ambiguous_addresses == {}
    assert Platform.SWIGGY not in res.resolved_addresses
    assert Platform.ZOMATO in res.resolved_addresses
    assert res.resolved_addresses[Platform.ZOMATO].address_id == "zm-101"
    assert len(res.comparisons) == 1
    comp = res.comparisons[0]
    assert comp.swiggy.status is PlatformQuoteStatus.PLATFORM_ERROR
    assert comp.swiggy.status_reason is not None
    assert "deleted-999" in comp.swiggy.status_reason
    assert comp.zomato.status is PlatformQuoteStatus.AVAILABLE
    assert comp.zomato.cost is not None
    assert comp.zomato.cost.final_payable_inr == Decimal("350.00")
