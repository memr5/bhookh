# Research: Reconcile Cost Breakdown Math

**Feature**: `011-reconcile-cost-breakdown` | **Date**: 2026-12-22

## Decision 1: Additive Backward-Compatible Fields on `LandedCostBreakdown`

- **Decision**: Add four optional defaulted fields to `LandedCostBreakdown` in `src/bhookh/models/comparison.py`:
  - `other_charges_inr: Decimal = Field(default=Decimal("0.00"), ge=0)` — bundled/combined non-tax or unclassified charges (e.g., when Swiggy reports a combined "taxes & charges" figure instead of pure GST).
  - `other_discount_inr: Decimal = Field(default=Decimal("0.00"), ge=0)` — automatic non-coupon discounts or fee waivers (e.g., Zomato Gold free delivery, automatic delivery waiver, merchant discount).
  - `other_discount_label: str | None = None` — short human-readable label for the automatic discount/waiver when reported by the platform.
  - `rounding_adjustment_inr: Decimal = Field(default=Decimal("0.00"))` — signed rounding adjustment (positive or negative, e.g. `+0.02` when `101.98` rounds to `102.00`).
- **Rationale**: Keeps the design simple (Constitution Principle I), uses `Decimal` exclusively (Principle III), preserves backward compatibility with all existing callers and serialized JSON payloads (FR-010), and avoids speculative multi-tier nested fee schemas.
- **Alternatives considered**:
  - *A list of arbitrary `{label, amount}` line items*: Rejected as overly generic, harder to compare side-by-side in CLI/web tables, and less reliable for structured LLM output.
  - *Mutating `final_payable_inr` to equal the sum of displayed fees*: Rejected because live platform `final_payable_inr` is authoritative for actual checkout cost and winner determination.

## Decision 2: Deterministic Computed Reconciliation Properties

- **Decision**: Expose exact derived values on `LandedCostBreakdown` via Pydantic `@computed_field` properties (or helper properties included in JSON serialization):
  - `itemized_subtotal_inr` (internal helper): `item_subtotal + packaging + delivery + surge + platform + taxes_gst + other_charges - coupon_discount - other_discount + rounding_adjustment`.
  - `reconciliation_diff_inr -> Decimal`: `_quantize_inr(final_payable_inr - itemized_subtotal_inr)`.
  - `is_reconciled -> bool`: `reconciliation_diff_inr == Decimal("0.00")`.
- **Rationale**: Single source of truth (Constitution Principle II) computed deterministically from the validated `Decimal` fields rather than trusting an LLM to do arithmetic. Using `@computed_field` ensures JSON output (`--json` CLI and `/api/compare` SSE) automatically exposes `reconciliation_diff_inr` without requiring callers to re-implement the formula.
- **Alternatives considered**:
  - *Rejecting unreconciled `LandedCostBreakdown` with a Pydantic `ValidationError`*: Rejected because a live platform API change or omitted field would crash the whole platform worker instead of degrading transparently with a reconciliation warning.

## Decision 3: Worker Extraction Prompts & Tool Override Guidance

- **Decision**: Update `_SWIGGY_SYSTEM_PROMPT` and `_ZOMATO_SYSTEM_PROMPT` in `src/bhookh/agent/nodes.py` and the `get_food_cart` / `create_cart` descriptions in `src/bhookh/mcp/tool_overrides.json` with concise rules:
  - Record net delivery/platform fees when free/waived, OR record the gross fee plus the offsetting waiver in `other_discount_inr` (with `other_discount_label`). Never double-count the same discount in both `coupon` and `other_discount_inr`.
  - Put only pure tax/GST in `taxes_gst_inr`; put bundled/combined charges (e.g., "taxes & charges" without GST breakdown, small-order fee) in `other_charges_inr`.
  - Put minor bill rounding (`±₹0.01` to `±₹0.99`) in `rounding_adjustment_inr`.
  - Never fabricate `final_payable_inr`; copy the platform's live payable total verbatim.
- **Rationale**: Addresses the exact root causes observed in the Burger King comparison (Zomato `₹63.74` waiver omitted; Swiggy `₹26.98` bundled charges stuffed into GST and `₹0.02` rounding omitted) with minimal prompt token overhead.
- **Alternatives considered**:
  - *Custom regex parsers per platform MCP payload*: Rejected because Swiggy and Zomato MCP response shapes vary and already feed into the LLM worker; structured fields + deterministic reconciliation provide reliable guarantees without brittle scraping.

## Decision 4: Transparent CLI and Web Rendering

- **Decision**:
  - In `src/bhookh/cli/render.py`: Render `Other / Combined Charges`, `Discount / Waiver`, `Rounding Adjustment`, and `Unexplained Adjustment` rows **only when non-zero on at least one platform**, keeping exact-match comparisons clean (SC-004). When `abs(reconciliation_diff_inr) > Decimal("0.00")`, print a concise yellow note clarifying that the platform's live payable total is authoritative.
  - In `src/bhookh/web/static/app.js`:
    - Update the receipt sheet (`renderReceiptSheet`) to show `Other charges`, `Discount / Waiver`, `Rounding`, and (only if non-zero) `Unexplained adjustment` using the exact new fields and `reconciliation_diff_inr` so the table always sums to `To pay`.
    - Update `buildKeyEdgeText` to include `other_charges_inr`, `other_discount_inr`, and `rounding_adjustment_inr` (and `reconciliation_diff_inr` as a fallback labeled `Other / adj.`) so winner explanations reflect net costs.
- **Rationale**: Both CLI and web outputs satisfy `sum(displayed rows) == Final Payable` to the exact paisa while preserving the clean layout for simple bills.
