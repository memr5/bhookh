"""Pydantic v2 domain models for cross-platform food price comparisons."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator

from bhookh.auth.models import DeliveryLocation as DeliveryLocation
from bhookh.auth.models import Platform

TWO_PLACES = Decimal("0.01")

DEFAULT_DISCLAIMER = (
    "Prices, delivery/surge fees, taxes, and coupon availability are live point-in-time "
    "estimates from Swiggy Food and Zomato and may change before you check out. "
    "bhookh Phase 1 is strictly read-only and never places orders; compared items remain "
    "in your app cart for manual checkout."
)


def _quantize_inr(value: Decimal) -> Decimal:
    """Round a Decimal monetary value in INR to 2 decimal places.

    Args:
        value: Monetary value in INR.

    Returns:
        Value quantized to 2 decimal places using ``ROUND_HALF_UP``.
    """
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class QueryIntent(StrEnum):
    """High-level user intent parsed from a natural-language food query."""

    SPECIFIC_DISH = "specific_dish"
    CRAVING_DISCOVERY = "craving_discovery"
    MULTI_ITEM_MEAL = "multi_item_meal"
    ORDER_ATTEMPT = "order_attempt"


class RequestedItem(BaseModel):
    """Single dish or item requested by the user.

    Attributes:
        name: Non-empty dish or item name.
        quantity: Requested item quantity (at least 1).
        variant_hint: Optional portion or variant preference (e.g. ``"Half"``, ``"Boneless"``).
    """

    name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1)
    variant_hint: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            msg = "RequestedItem.name must not be blank."
            raise ValueError(msg)
        return cleaned


class QueryConstraints(BaseModel):
    """Optional filters extracted from the user's natural-language query.

    Attributes:
        max_budget_inr: Maximum landed-cost budget in INR (strictly positive if set).
        dietary: Dietary preference (``"veg"``, ``"non_veg"``, or ``"any"``).
        cuisine: Optional cuisine preference (e.g. ``"Hyderabadi"``, ``"North Indian"``).
        fast_delivery: Whether the user explicitly prioritized fast delivery / low ETA.
    """

    max_budget_inr: Decimal | None = Field(default=None, gt=0)
    dietary: Literal["veg", "non_veg", "any"] = "any"
    cuisine: str | None = None
    fast_delivery: bool = False

    @field_validator("max_budget_inr")
    @classmethod
    def _quantize_budget(cls, value: Decimal | None) -> Decimal | None:
        return _quantize_inr(value) if value is not None else None


class FoodQuery(BaseModel):
    """Structured representation of the user's natural-language food query.

    Attributes:
        raw_query: Original natural-language user input.
        intent: Classified query intent.
        restaurant_name: Target restaurant name if specified.
        items: Requested dishes/items with quantities and optional variant hints.
        constraints: Optional budget, dietary, cuisine, and ETA constraints.
        address_hint: Optional saved delivery address label mentioned in the query.
    """

    raw_query: str = Field(min_length=1)
    intent: QueryIntent
    restaurant_name: str | None = None
    items: list[RequestedItem] = Field(default_factory=list)
    constraints: QueryConstraints = Field(default_factory=QueryConstraints)
    address_hint: str | None = None


class CouponApplied(BaseModel):
    """Best eligible coupon automatically applied to a platform's cart.

    Attributes:
        code: Coupon code string.
        discount_inr: Discount amount in INR (non-negative).
        description: Optional human-readable offer summary.
    """

    code: str = Field(min_length=1)
    discount_inr: Decimal = Field(ge=0)
    description: str | None = None

    @field_validator("discount_inr")
    @classmethod
    def _quantize_discount(cls, value: Decimal) -> Decimal:
        return _quantize_inr(value)


class LandedCostBreakdown(BaseModel):
    """Itemized live checkout cost for one platform in INR.

    Attributes:
        item_subtotal_inr: Sum of menu item prices before fees and discounts.
        packaging_fee_inr: Restaurant packaging charges.
        delivery_fee_inr: Delivery fee (net payable, or gross when offset by ``other_discount_inr``).
        surge_fee_inr: Separate surge/rain fee when reported independently.
        platform_fee_inr: Platform convenience fee.
        taxes_gst_inr: Pure GST and restaurant taxes when itemized.
        other_charges_inr: Combined/bundled non-tax or unclassified charges.
        coupon: Best eligible coupon applied to the cart, if any.
        other_discount_inr: Automatic non-coupon discount or fee waiver (e.g. free delivery).
        other_discount_label: Optional label describing ``other_discount_inr``.
        rounding_adjustment_inr: Signed bill rounding adjustment (positive or negative).
        final_payable_inr: Authoritative live payable total reported by the platform.
        nearby_threshold_offer: Optional note about an ineligible higher-MOV coupon.
    """

    item_subtotal_inr: Decimal = Field(ge=0)
    packaging_fee_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    delivery_fee_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    surge_fee_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    platform_fee_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    taxes_gst_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    other_charges_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    coupon: CouponApplied | None = None
    other_discount_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    other_discount_label: str | None = None
    rounding_adjustment_inr: Decimal = Field(default=Decimal("0.00"))
    final_payable_inr: Decimal = Field(ge=0)
    nearby_threshold_offer: str | None = None

    @field_validator(
        "item_subtotal_inr",
        "packaging_fee_inr",
        "delivery_fee_inr",
        "surge_fee_inr",
        "platform_fee_inr",
        "taxes_gst_inr",
        "other_charges_inr",
        "other_discount_inr",
        "rounding_adjustment_inr",
        "final_payable_inr",
    )
    @classmethod
    def _quantize_money(cls, value: Decimal) -> Decimal:
        return _quantize_inr(value)

    @field_validator("other_discount_label")
    @classmethod
    def _normalize_discount_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @computed_field
    @property
    def reconciliation_diff_inr(self) -> Decimal:
        """Compute exact difference between ``final_payable_inr`` and itemized components.

        Returns:
            Signed INR difference (``0.00`` when all line items reconcile exactly).
        """
        coupon_discount = self.coupon.discount_inr if self.coupon is not None else Decimal("0.00")
        itemized_total = (
            self.item_subtotal_inr
            + self.packaging_fee_inr
            + self.delivery_fee_inr
            + self.surge_fee_inr
            + self.platform_fee_inr
            + self.taxes_gst_inr
            + self.other_charges_inr
            - coupon_discount
            - self.other_discount_inr
            + self.rounding_adjustment_inr
        )
        return _quantize_inr(self.final_payable_inr - itemized_total)

    @computed_field
    @property
    def is_reconciled(self) -> bool:
        """Return whether itemized components sum exactly to ``final_payable_inr``.

        Returns:
            ``True`` when ``reconciliation_diff_inr`` is ``0.00``.
        """
        return self.reconciliation_diff_inr == Decimal("0.00")


class PlatformQuoteStatus(StrEnum):
    """Availability and outcome status for a single platform worker."""

    AVAILABLE = "available"
    NOT_LISTED = "not_listed"
    CLOSED = "closed"
    OUT_OF_STOCK = "out_of_stock"
    AUTH_REQUIRED = "auth_required"
    PLATFORM_ERROR = "platform_error"


class MatchedItemLine(BaseModel):
    """One matched menu item line inside a platform quote.

    Attributes:
        requested_name: Dish name from the user's request.
        platform_item_name: Exact menu item name on the platform.
        quantity: Quantity added to the cart.
        unit_price_inr: Menu unit price in INR.
        variant: Portion size or variant label (e.g. ``"Half"``, ``"500ml"``).
        is_veg: Vegetarian flag if reported by the platform.
        available: Whether the item is currently in stock.
        variant_mismatch_note: Explicit warning when portion/variant differs across platforms.
    """

    requested_name: str = Field(min_length=1)
    platform_item_name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1)
    unit_price_inr: Decimal = Field(ge=0)
    variant: str | None = None
    is_veg: bool | None = None
    available: bool = True
    variant_mismatch_note: str | None = None

    @field_validator("unit_price_inr")
    @classmethod
    def _quantize_unit_price(cls, value: Decimal) -> Decimal:
        return _quantize_inr(value)


def validate_platform_cart_url(platform: Platform, url: str | None) -> str | None:
    """Validate and normalize a platform cart or checkout URL.

    Trims surrounding whitespace and accepts any URL starting with ``https://``.
    Returns ``None`` for missing, empty, or non-``https://`` values.

    Args:
        platform: Target food delivery platform (retained for call-site compatibility).
        url: Raw cart or checkout URL candidate.

    Returns:
        Trimmed URL string if it starts with ``https://``, otherwise ``None``.
    """
    del platform
    if url is None:
        return None
    cleaned = url.strip()
    if cleaned.startswith("https://"):
        return cleaned
    return None


class PlatformQuote(BaseModel):
    """Complete result produced by a single platform worker node.

    Attributes:
        platform: Target platform (Swiggy Food or Zomato).
        status: Quote availability or error status.
        restaurant_name: Matched restaurant name on the platform.
        branch_locality: Matched branch or locality label.
        rating: Restaurant rating (e.g. ``4.4``).
        distance_km: Delivery distance in kilometers.
        eta_minutes: Delivery ETA string (e.g. ``"25-30 mins"``).
        items: Matched menu item lines.
        missing_items: Requested items that are out of stock or absent on this platform.
        cost: Itemized landed-cost breakdown when available.
        cart_url: Validated direct cart or checkout URL for manual ordering, if available.
        status_reason: Human-readable explanation required when ``status != AVAILABLE``.
    """

    platform: Platform
    status: PlatformQuoteStatus
    restaurant_name: str | None = None
    branch_locality: str | None = None
    rating: float | None = None
    distance_km: float | None = None
    eta_minutes: str | None = None
    items: list[MatchedItemLine] = Field(default_factory=list)
    missing_items: list[str] = Field(default_factory=list)
    cost: LandedCostBreakdown | None = None
    cart_url: str | None = None
    status_reason: str | None = None

    @model_validator(mode="after")
    def _ensure_status_and_cart_url(self) -> PlatformQuote:
        if self.status is not PlatformQuoteStatus.AVAILABLE:
            if not self.status_reason:
                self.status_reason = f"{self.platform.value.title()} status: {self.status.value}."
            self.cart_url = None
        else:
            self.cart_url = validate_platform_cart_url(self.platform, self.cart_url)
        return self


class RestaurantComparison(BaseModel):
    """Paired cross-platform comparison for a single restaurant option.

    Attributes:
        canonical_restaurant_name: Unified restaurant name for display.
        branch_locality: Branch or locality label if known.
        swiggy: Quote from Swiggy Food.
        zomato: Quote from Zomato.
        cheaper_platform: Platform with lower final payable total, or ``None`` if tie/partial.
        savings_inr: Exact INR savings between platforms when both are fully comparable.
        variant_mismatch_warnings: Explicit warnings when item variants/portions differ.
    """

    canonical_restaurant_name: str = Field(min_length=1)
    branch_locality: str | None = None
    swiggy: PlatformQuote
    zomato: PlatformQuote
    cheaper_platform: Platform | None = None
    savings_inr: Decimal | None = None
    variant_mismatch_warnings: list[str] = Field(default_factory=list)

    @field_validator("savings_inr")
    @classmethod
    def _quantize_savings(cls, value: Decimal | None) -> Decimal | None:
        return _quantize_inr(value) if value is not None else None


class ResolvedAddress(BaseModel):
    """Structured per-platform resolved delivery address used during a comparison.

    Attributes:
        platform: Target platform (``Platform.SWIGGY`` or ``Platform.ZOMATO``).
        address_id: Native platform address identifier used for delivery lookup.
        badge: Deterministic short badge for this address.
        label: User-assigned address label.
        display_name: Platform-unique human-readable display name.
        formatted_address: Full street address string.
        used_default: ``True`` when the platform's default address was used.
        warning: Optional surfaced fallback warning (e.g. unmatched hint notice).
    """

    platform: Platform
    address_id: str = Field(min_length=1)
    badge: str = Field(min_length=1)
    label: str = Field(min_length=1)
    display_name: str = Field(min_length=1)
    formatted_address: str = ""
    used_default: bool = False
    warning: str | None = None


class ComparisonResult(BaseModel):
    """Top-level structured output of the LangGraph comparator workflow.

    Attributes:
        query: Parsed user query.
        resolved_addresses: Per-platform structured resolved delivery address metadata.
        ambiguous_addresses: Per-platform structured ambiguous candidate addresses
            when a free-text hint matched 2+ saved addresses.
        comparisons: Ranked list of paired restaurant comparisons.
        clarification_needed: Whether the user must clarify an ambiguous query or address.
        clarification_question: Follow-up question posed when ``clarification_needed`` is True.
        read_only_refusal: Phase 1 read-only refusal message when ``intent == ORDER_ATTEMPT``.
        partial_availability_notices: Notices explaining single-platform degradation or auth gaps.
        disclaimer: Mandatory live point-in-time estimate disclaimer.
    """

    query: FoodQuery
    resolved_addresses: dict[Platform, ResolvedAddress] = Field(default_factory=dict)
    ambiguous_addresses: dict[Platform, list[DeliveryLocation]] = Field(default_factory=dict)
    comparisons: list[RestaurantComparison] = Field(default_factory=list)
    clarification_needed: bool = False
    clarification_question: str | None = None
    read_only_refusal: str | None = None
    partial_availability_notices: list[str] = Field(default_factory=list)
    disclaimer: str = DEFAULT_DISCLAIMER


def compute_winner_and_savings(
    swiggy: PlatformQuote,
    zomato: PlatformQuote,
) -> tuple[Platform | None, Decimal | None]:
    """Compute the cheaper platform and exact INR savings for a restaurant pair.

    Returns ``(None, None)`` whenever either platform is unavailable, lacks a cost
    breakdown, has missing items in a multi-item meal, or when both totals are equal.

    Args:
        swiggy: Swiggy Food quote.
        zomato: Zomato quote.

    Returns:
        Tuple of ``(cheaper_platform, savings_inr)``.
    """
    if (
        swiggy.status is not PlatformQuoteStatus.AVAILABLE
        or zomato.status is not PlatformQuoteStatus.AVAILABLE
        or swiggy.cost is None
        or zomato.cost is None
    ):
        return None, None

    # Do not declare a misleading winner when one platform is missing requested items
    if swiggy.missing_items or zomato.missing_items:
        return None, None

    diff = swiggy.cost.final_payable_inr - zomato.cost.final_payable_inr
    if diff == Decimal("0.00"):
        return None, Decimal("0.00")
    if diff < Decimal("0.00"):
        return Platform.SWIGGY, _quantize_inr(abs(diff))
    return Platform.ZOMATO, _quantize_inr(abs(diff))


def detect_variant_mismatches(
    swiggy: PlatformQuote,
    zomato: PlatformQuote,
) -> list[str]:
    """Identify portion or variant discrepancies between matched Swiggy and Zomato items.

    Also populates ``MatchedItemLine.variant_mismatch_note`` on mismatched lines.

    Args:
        swiggy: Swiggy Food quote.
        zomato: Zomato quote.

    Returns:
        List of human-readable variant mismatch warning strings.
    """
    warnings: list[str] = []
    if (
        swiggy.status is not PlatformQuoteStatus.AVAILABLE
        or zomato.status is not PlatformQuoteStatus.AVAILABLE
    ):
        return warnings

    zomato_by_req = {item.requested_name.strip().lower(): item for item in zomato.items}
    for s_item in swiggy.items:
        key = s_item.requested_name.strip().lower()
        z_item = zomato_by_req.get(key)
        if z_item is None:
            continue

        s_var = (s_item.variant or "").strip()
        z_var = (z_item.variant or "").strip()
        if s_var and z_var and s_var.lower() != z_var.lower():
            note = (
                f"Variant/portion differs for '{s_item.requested_name}': "
                f"Swiggy='{s_var}' vs Zomato='{z_var}'"
            )
            s_item.variant_mismatch_note = note
            z_item.variant_mismatch_note = note
            warnings.append(note)
        elif s_item.variant_mismatch_note:
            warnings.append(s_item.variant_mismatch_note)
        elif z_item.variant_mismatch_note:
            warnings.append(z_item.variant_mismatch_note)

    return warnings
