# Data Model: Reconcile Cost Breakdown Math

**Feature**: `011-reconcile-cost-breakdown` | **Date**: 2026-12-22

## Entity: `LandedCostBreakdown` (`src/bhookh/models/comparison.py`)

Represents the itemized live checkout cost for a single platform in INR. All monetary values use `Decimal` quantized to 2 decimal places (`ROUND_HALF_UP`).

### Fields

| Field | Type | Constraint / Default | Description |
| :--- | :--- | :--- | :--- |
| `item_subtotal_inr` | `Decimal` | `>= 0` (required) | Sum of menu item prices before fees and discounts. |
| `packaging_fee_inr` | `Decimal` | `>= 0`, default `0.00` | Restaurant packaging charges. |
| `delivery_fee_inr` | `Decimal` | `>= 0`, default `0.00` | Delivery fee (net payable, or gross when offset by `other_discount_inr`). |
| `surge_fee_inr` | `Decimal` | `>= 0`, default `0.00` | Separate surge/rain fee when reported independently. |
| `platform_fee_inr` | `Decimal` | `>= 0`, default `0.00` | Platform convenience fee. |
| `taxes_gst_inr` | `Decimal` | `>= 0`, default `0.00` | Pure GST and restaurant taxes when itemized. |
| `other_charges_inr` | `Decimal` | `>= 0`, default `0.00` | Combined/bundled non-tax or unclassified charges (e.g. "Taxes & Charges" when GST is not separated, small-order fee). |
| `coupon` | `CouponApplied \| None` | default `None` | Best eligible manual/promo coupon applied to the cart. |
| `other_discount_inr` | `Decimal` | `>= 0`, default `0.00` | Non-coupon automatic discount or fee waiver (e.g. free delivery, membership benefit, merchant promo). |
| `other_discount_label` | `str \| None` | default `None` | Optional short label describing `other_discount_inr` (stripped; blank coerced to `None`). |
| `rounding_adjustment_inr` | `Decimal` | signed (no `ge=0`), default `0.00` | Signed bill rounding adjustment (`+` rounded up, `-` rounded down). |
| `final_payable_inr` | `Decimal` | `>= 0` (required) | Authoritative live payable total reported by the platform. |
| `nearby_threshold_offer` | `str \| None` | default `None` | Optional note about an ineligible higher-MOV coupon. |

### Computed Fields (Derived Deterministically)

| Property | Type | Formula | Description |
| :--- | :--- | :--- | :--- |
| `reconciliation_diff_inr` | `Decimal` | `_quantize_inr(final_payable_inr - (item_subtotal_inr + packaging_fee_inr + delivery_fee_inr + surge_fee_inr + platform_fee_inr + taxes_gst_inr + other_charges_inr - coupon_discount - other_discount_inr + rounding_adjustment_inr))` | Exact unexplained difference between authoritative `final_payable_inr` and the sum of itemized lines. Zero when fully reconciled. |
| `is_reconciled` | `bool` | `reconciliation_diff_inr == Decimal("0.00")` | `True` when displayed itemized lines match `final_payable_inr` exactly. |

### Validation Rules

1. All monetary fields (`item_subtotal_inr`, `packaging_fee_inr`, `delivery_fee_inr`, `surge_fee_inr`, `platform_fee_inr`, `taxes_gst_inr`, `other_charges_inr`, `other_discount_inr`, `rounding_adjustment_inr`, `final_payable_inr`) are quantized to `0.01` via `_quantize_inr`.
2. Non-negative constraint (`ge=0`) applies to every monetary field **except** `rounding_adjustment_inr`, which may be negative, zero, or positive.
3. Blank or whitespace-only `other_discount_label` is normalized to `None`.
4. `reconciliation_diff_inr` is computed dynamically (never accepted as untrusted input to override the arithmetic).
5. `compute_winner_and_savings` continues to compare authoritative `final_payable_inr` values directly.
