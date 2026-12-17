"""Unit tests for comparison domain models, savings math, and variant-mismatch flags."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from bhookh.agent.nodes import select_delivery_location
from bhookh.auth.models import Platform
from bhookh.models.comparison import (
    CouponApplied,
    DeliveryLocation,
    LandedCostBreakdown,
    MatchedItemLine,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryConstraints,
    RequestedItem,
    compute_winner_and_savings,
    detect_variant_mismatches,
)


def _make_quote(
    platform: Platform,
    final_payable: str,
    *,
    variant: str | None = "Half",
    missing_items: list[str] | None = None,
    status: PlatformQuoteStatus = PlatformQuoteStatus.AVAILABLE,
) -> PlatformQuote:
    cost = (
        LandedCostBreakdown(
            item_subtotal_inr=Decimal("320.00"),
            packaging_fee_inr=Decimal("20.00"),
            delivery_fee_inr=Decimal("35.00"),
            platform_fee_inr=Decimal("10.00"),
            taxes_gst_inr=Decimal("18.50"),
            coupon=CouponApplied(code="SAVE50", discount_inr=Decimal("50.00")),
            final_payable_inr=Decimal(final_payable),
        )
        if status is PlatformQuoteStatus.AVAILABLE
        else None
    )
    return PlatformQuote(
        platform=platform,
        status=status,
        restaurant_name="Meghana Foods",
        items=[
            MatchedItemLine(
                requested_name="Chicken Biryani",
                platform_item_name="Meghana Special Chicken Biryani",
                quantity=1,
                unit_price_inr=Decimal("320.00"),
                variant=variant,
                is_veg=False,
            )
        ],
        missing_items=missing_items or [],
        cost=cost,
    )


def test_landed_cost_quantizes_decimals_and_rejects_negative_values() -> None:
    cost = LandedCostBreakdown(
        item_subtotal_inr=Decimal("299.995"),
        packaging_fee_inr=Decimal("15"),
        delivery_fee_inr=Decimal("25.5"),
        platform_fee_inr=Decimal("6"),
        taxes_gst_inr=Decimal("17.123"),
        final_payable_inr=Decimal("363.618"),
    )
    assert cost.item_subtotal_inr == Decimal("300.00")
    assert cost.taxes_gst_inr == Decimal("17.12")
    assert cost.final_payable_inr == Decimal("363.62")

    with pytest.raises(ValidationError):
        LandedCostBreakdown(
            item_subtotal_inr=Decimal("-10"),
            final_payable_inr=Decimal("100"),
        )

    with pytest.raises(ValidationError):
        QueryConstraints(max_budget_inr=Decimal("0"))

    with pytest.raises(ValidationError):
        RequestedItem(name="   ", quantity=1)


def test_compute_winner_and_savings_math() -> None:
    sw = _make_quote(Platform.SWIGGY, "345.00")
    zm = _make_quote(Platform.ZOMATO, "372.50")
    winner, savings = compute_winner_and_savings(sw, zm)
    assert winner is Platform.SWIGGY
    assert savings == Decimal("27.50")

    # Tie
    sw_tie = _make_quote(Platform.SWIGGY, "350.00")
    zm_tie = _make_quote(Platform.ZOMATO, "350.00")
    assert compute_winner_and_savings(sw_tie, zm_tie) == (None, Decimal("0.00"))

    # Missing items prevent misleading winner
    zm_missing = _make_quote(Platform.ZOMATO, "290.00", missing_items=["Gulab Jamun"])
    assert compute_winner_and_savings(sw, zm_missing) == (None, None)

    # Single platform unavailable
    zm_closed = _make_quote(Platform.ZOMATO, "0.00", status=PlatformQuoteStatus.CLOSED)
    assert compute_winner_and_savings(sw, zm_closed) == (None, None)


def test_detect_variant_mismatches_flags_portion_differences() -> None:
    sw = _make_quote(Platform.SWIGGY, "340.00", variant="Half (500ml)")
    zm = _make_quote(Platform.ZOMATO, "410.00", variant="Full (750ml)")
    warnings = detect_variant_mismatches(sw, zm)
    assert len(warnings) == 1
    assert "Half (500ml)" in warnings[0]
    assert "Full (750ml)" in warnings[0]
    assert sw.items[0].variant_mismatch_note == warnings[0]
    assert zm.items[0].variant_mismatch_note == warnings[0]


def test_select_delivery_location_matches_hint_or_default_or_empty() -> None:
    locs = [
        DeliveryLocation(platform=Platform.SWIGGY, address_id="a1", label="Home", is_default=True),
        DeliveryLocation(platform=Platform.SWIGGY, address_id="a2", label="Work", is_default=False),
    ]
    selected, warn = select_delivery_location(locs, "Work")
    assert selected is not None
    assert selected.address_id == "a2"
    assert warn is None

    selected_def, warn_def = select_delivery_location(locs, None)
    assert selected_def is not None
    assert selected_def.label == "Home"
    assert warn_def is None

    none_loc, empty_warn = select_delivery_location([], None)
    assert none_loc is None
    assert empty_warn is not None
    assert "No saved delivery addresses" in empty_warn
