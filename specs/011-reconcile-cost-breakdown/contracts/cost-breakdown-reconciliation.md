# Contract: Cost Breakdown Reconciliation & Display

**Feature**: `011-reconcile-cost-breakdown` | **Date**: 2026-12-22

## 1. JSON Contract (`bhookh compare --json` and `/api/compare` SSE)

Each platform quote's `cost` object preserves all existing keys and adds:

```json
{
  "item_subtotal_inr": "75.00",
  "packaging_fee_inr": "0.00",
  "delivery_fee_inr": "66.00",
  "surge_fee_inr": "0.00",
  "platform_fee_inr": "14.99",
  "taxes_gst_inr": "5.26",
  "other_charges_inr": "0.00",
  "coupon": null,
  "other_discount_inr": "63.74",
  "other_discount_label": "Free delivery waiver",
  "rounding_adjustment_inr": "0.00",
  "final_payable_inr": "97.51",
  "nearby_threshold_offer": null,
  "reconciliation_diff_inr": "0.00",
  "is_reconciled": true
}
```

## 2. Terminal Table Contract (`src/bhookh/cli/render.py`)

Always-shown rows (existing order preserved):
- `Matched Item(s)`
- `Item Subtotal`
- `Packaging Fee`
- `Delivery Fee`
- `Surge Fee`
- `Platform Fee`
- `Taxes & GST`

Conditional rows (shown only when non-zero on at least one available platform):
- `Other Charges` — displays `other_charges_inr`
- `Coupon Applied` — always shown (existing contract)
- `Discount / Waiver` — displays `-₹X.XX` (with `other_discount_label` when present)
- `Rounding` — displays signed `+₹X.XX` / `-₹X.XX` / `₹0.00`
- `Unexplained Adj.` — displays signed `reconciliation_diff_inr` when non-zero

Always-shown footer rows:
- `Final Payable`
- `ETA / Rating`

Reconciliation notice (only when `abs(reconciliation_diff_inr) > Decimal("0.00")` on either available platform):
- Concise warning beneath the table noting the platform's unexplained adjustment and confirming the live Final Payable total is authoritative.

## 3. Web Receipt & Key-Edge Contract (`src/bhookh/web/static/app.js`)

Receipt sheet rows:
- Existing required labels preserved for contract compatibility: `Items`, `Packaging`, `Delivery`, `Surge / Rain` (when non-zero), `GST & platform fee`, `Coupon`, `To pay`.
- Additional conditional rows (shown only when non-zero on at least one platform):
  - `Other charges` (`other_charges_inr`)
  - `Discount / Waiver` (`other_discount_inr`, negative, with `other_discount_label` subtext)
  - `Rounding` (`rounding_adjustment_inr`, signed)
  - `Unexplained adjustment` (`reconciliation_diff_inr`, signed, only when non-zero)

`buildKeyEdgeText` components include:
- `Delivery`, `Coupon`, `Discount / Waiver`, `Packaging`, `Surge fee`, `GST & platform fee`, `Other charges`, `Item price`, and (only when non-zero) `Rounding / adj.`.
