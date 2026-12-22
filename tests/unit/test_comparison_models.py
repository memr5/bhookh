"""Unit tests for comparison domain models, savings math, and variant-mismatch flags."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from bhookh.auth.models import Platform
from bhookh.mcp.addresses import resolve_delivery_location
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
    validate_platform_cart_url,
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


def test_resolve_delivery_location_matches_hint_or_default_or_empty() -> None:
    locs = [
        DeliveryLocation(platform=Platform.SWIGGY, address_id="a1", label="Home", is_default=True),
        DeliveryLocation(platform=Platform.SWIGGY, address_id="a2", label="Work", is_default=False),
    ]
    res_work = resolve_delivery_location(locs, "Work")
    assert res_work.selected is not None
    assert res_work.selected.address_id == "a2"
    assert res_work.warning is None

    res_def = resolve_delivery_location(locs, None)
    assert res_def.selected is not None
    assert res_def.selected.label == "Home"
    assert res_def.warning is None

    res_empty = resolve_delivery_location([], None)
    assert res_empty.selected is None
    assert res_empty.warning is not None
    assert "No saved delivery addresses" in res_empty.warning


def test_validate_platform_cart_url_accepts_valid_platform_links() -> None:
    assert (
        validate_platform_cart_url(Platform.SWIGGY, "  https://www.swiggy.com/checkout  ")
        == "https://www.swiggy.com/checkout"
    )
    assert (
        validate_platform_cart_url(Platform.SWIGGY, "https://swiggy.com/cart")
        == "https://swiggy.com/cart"
    )
    assert (
        validate_platform_cart_url(Platform.SWIGGY, "https://swiggy.onelink.me/abc123")
        == "https://swiggy.onelink.me/abc123"
    )
    assert (
        validate_platform_cart_url(Platform.SWIGGY, "swiggy://cart?id=123")
        == "swiggy://cart?id=123"
    )

    assert (
        validate_platform_cart_url(Platform.ZOMATO, "https://www.zomato.com/cart")
        == "https://www.zomato.com/cart"
    )
    assert (
        validate_platform_cart_url(Platform.ZOMATO, "https://zomato.com/checkout")
        == "https://zomato.com/checkout"
    )
    assert (
        validate_platform_cart_url(Platform.ZOMATO, "https://zoma.to/cart/abc")
        == "https://zoma.to/cart/abc"
    )
    assert (
        validate_platform_cart_url(Platform.ZOMATO, "https://zomato.onelink.me/xyz")
        == "https://zomato.onelink.me/xyz"
    )
    assert (
        validate_platform_cart_url(Platform.ZOMATO, "zomato://cart/checkout")
        == "zomato://cart/checkout"
    )


@pytest.mark.parametrize(
    ("platform", "bad_url"),
    [
        (Platform.SWIGGY, None),
        (Platform.SWIGGY, ""),
        (Platform.SWIGGY, "   "),
        (Platform.SWIGGY, "N/A"),
        (Platform.SWIGGY, "http://www.swiggy.com/checkout"),
        (Platform.SWIGGY, "javascript:alert(1)"),
        (Platform.SWIGGY, "file:///etc/passwd"),
        (Platform.SWIGGY, "https://evil.example/checkout"),
        (Platform.SWIGGY, "https://evilswiggy.com/checkout"),
        (Platform.SWIGGY, "https://www.zomato.com/cart"),
        (Platform.SWIGGY, "zomato://cart"),
        (Platform.SWIGGY, "swiggy://"),
        (Platform.SWIGGY, "https://www.swiggy.com/check out"),
        (Platform.ZOMATO, "https://www.swiggy.com/checkout"),
        (Platform.ZOMATO, "https://notzomato.com/cart"),
        (Platform.ZOMATO, "http://www.zomato.com/cart"),
        (Platform.ZOMATO, "zomato://"),
    ],
)
def test_validate_platform_cart_url_rejects_invalid_or_untrusted_links(
    platform: Platform,
    bad_url: str | None,
) -> None:
    assert validate_platform_cart_url(platform, bad_url) is None


def test_platform_quote_validates_and_gates_cart_url_by_availability() -> None:
    avail = PlatformQuote(
        platform=Platform.SWIGGY,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Meghana Foods",
        cart_url=" https://www.swiggy.com/checkout ",
    )
    assert avail.cart_url == "https://www.swiggy.com/checkout"

    sanitized = PlatformQuote(
        platform=Platform.ZOMATO,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Meghana Foods",
        cart_url="https://evil.example/cart",
    )
    assert sanitized.cart_url is None

    unavailable = PlatformQuote(
        platform=Platform.SWIGGY,
        status=PlatformQuoteStatus.CLOSED,
        cart_url="https://www.swiggy.com/checkout",
    )
    assert unavailable.cart_url is None


def test_landed_cost_reconciliation_fields_defaults_and_validation() -> None:
    cost = LandedCostBreakdown(
        item_subtotal_inr=Decimal("100.00"),
        taxes_gst_inr=Decimal("5.00"),
        final_payable_inr=Decimal("105.00"),
    )
    assert cost.other_charges_inr == Decimal("0.00")
    assert cost.other_discount_inr == Decimal("0.00")
    assert cost.other_discount_label is None
    assert cost.rounding_adjustment_inr == Decimal("0.00")
    assert cost.reconciliation_diff_inr == Decimal("0.00")
    assert cost.is_reconciled is True

    # Blank label normalizes to None; rounding accepts signed decimals quantized to 2dp
    signed = LandedCostBreakdown(
        item_subtotal_inr=Decimal("100.00"),
        other_discount_inr=Decimal("10.005"),
        other_discount_label="   ",
        rounding_adjustment_inr=Decimal("-0.236"),
        final_payable_inr=Decimal("89.75"),
    )
    assert signed.other_discount_inr == Decimal("10.01")
    assert signed.other_discount_label is None
    assert signed.rounding_adjustment_inr == Decimal("-0.24")
    assert signed.reconciliation_diff_inr == Decimal("0.00")
    assert signed.is_reconciled is True

    with pytest.raises(ValidationError):
        LandedCostBreakdown(
            item_subtotal_inr=Decimal("100.00"),
            other_charges_inr=Decimal("-1.00"),
            final_payable_inr=Decimal("99.00"),
        )

    with pytest.raises(ValidationError):
        LandedCostBreakdown(
            item_subtotal_inr=Decimal("100.00"),
            other_discount_inr=Decimal("-5.00"),
            final_payable_inr=Decimal("95.00"),
        )


def test_landed_cost_burger_king_reconciliation_and_unexplained_diff() -> None:
    # Zomato: 75 + 66 + 14.99 + 5.26 - 63.74 = 97.51
    zomato = LandedCostBreakdown(
        item_subtotal_inr=Decimal("75.00"),
        delivery_fee_inr=Decimal("66.00"),
        platform_fee_inr=Decimal("14.99"),
        taxes_gst_inr=Decimal("5.26"),
        other_discount_inr=Decimal("63.74"),
        other_discount_label="Free delivery waiver",
        final_payable_inr=Decimal("97.51"),
    )
    assert zomato.reconciliation_diff_inr == Decimal("0.00")
    assert zomato.is_reconciled is True

    # Swiggy: 75 + 26.98 (bundled charges) + 0.02 rounding = 102.00
    swiggy = LandedCostBreakdown(
        item_subtotal_inr=Decimal("75.00"),
        other_charges_inr=Decimal("26.98"),
        rounding_adjustment_inr=Decimal("0.02"),
        final_payable_inr=Decimal("102.00"),
    )
    assert swiggy.reconciliation_diff_inr == Decimal("0.00")
    assert swiggy.is_reconciled is True

    # Unexplained residual difference stays visible without overriding final_payable_inr
    unreconciled = LandedCostBreakdown(
        item_subtotal_inr=Decimal("75.00"),
        delivery_fee_inr=Decimal("66.00"),
        platform_fee_inr=Decimal("14.99"),
        taxes_gst_inr=Decimal("5.26"),
        final_payable_inr=Decimal("97.51"),
    )
    assert unreconciled.reconciliation_diff_inr == Decimal("-63.74")
    assert unreconciled.is_reconciled is False

    # JSON serialization includes computed reconciliation fields
    dumped = unreconciled.model_dump(mode="json")
    assert dumped["reconciliation_diff_inr"] == "-63.74"
    assert dumped["is_reconciled"] is False
