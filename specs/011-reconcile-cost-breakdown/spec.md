# Feature Specification: Reconcile Cost Breakdown Math

**Feature Branch**: `011-reconcile-cost-breakdown`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Math is not mathing for the final comparison - I used 'I want to have a burger from burger king' for testing. Output shows Swiggy Food: Item Subtotal ₹75.00, Taxes & GST ₹26.98, Final Payable ₹102.00 (gap ₹0.02, and ₹26.98 is ~36% of ₹75.00); Zomato: Item Subtotal ₹75.00, Delivery Fee ₹66.00, Platform Fee ₹14.99, Taxes & GST ₹5.26, Coupon Applied None, Final Payable ₹97.51 (sum is ₹161.25 vs ₹97.51, unexplained ₹63.74 gap)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Line Items Always Reconcile to Final Payable (Priority: P1)

When a user compares prices for a food order across Swiggy Food and Zomato, every column in the cost breakdown must add up transparently to the displayed Final Payable total. Any fee waivers, membership benefits (such as free delivery), automatic non-coupon discounts, bundled platform charges, or rounding adjustments returned by a platform must be explicitly accounted for as labeled lines instead of leaving an unexplained arithmetic gap.

**Why this priority**: A price comparator loses user trust immediately when the displayed numbers visibly fail basic addition (for example, `₹75.00 + ₹66.00 + ₹14.99 + ₹5.26 = ₹161.25` displayed above a Final Payable of `₹97.51`). Reconciled math is the core value of the comparison table.

**Independent Test**: Run a comparison where one platform reports a gross delivery fee alongside an automatic delivery waiver or non-coupon discount, and verify that the displayed itemized lines (subtotal + fees + taxes + other charges − discounts/waivers + rounding) equal the Final Payable total within `₹0.00`.

**Acceptance Scenarios**:

1. **Given** a platform returns a gross delivery fee of `₹66.00`, platform fee of `₹14.99`, taxes of `₹5.26`, item subtotal of `₹75.00`, no manual coupon code, and a final payable total of `₹97.51`, **When** the comparison is presented to the user, **Then** the automatic discount/fee waiver (e.g., `−₹63.74` or equivalent categorized waiver/discount lines) is displayed so that the column sums visibly to `₹97.51`.
2. **Given** a platform rounds its bill to the nearest rupee (e.g., itemized total `₹101.98` vs. final payable `₹102.00`), **When** the comparison is presented, **Then** the `₹0.02` rounding adjustment is shown explicitly so the displayed column matches `₹102.00` exactly.
3. **Given** both platforms return fully itemized fees, taxes, discounts, and rounding with no missing breakdown lines, **When** a user sums the displayed rows for either column, **Then** the sum equals Final Payable exactly (`₹0.00` unexplained difference).

---

### User Story 2 - Accurate Fee & Tax Categorization Without Mislabeling (Priority: P1)

When a platform reports combined or bundled charges (for example, "Taxes and Charges" totaling `₹26.98` on a `₹75.00` burger) rather than pure restaurant GST, the comparison must not mislabel those bundled charges purely as "Taxes & GST". Separate fees (delivery, packaging, surge/rain, platform convenience fee, and taxes/GST) must be reported in their proper rows when itemized; when a platform only provides a combined charges figure, it must be clearly labeled as combined charges rather than misrepresented as GST alone.

**Why this priority**: Showing `₹26.98` as "Taxes & GST" on a `₹75.00` item (~36% tax) misleads users about why one platform is more expensive than the other and breaks fee-by-fee comparison insights (such as "why is Swiggy more expensive?").

**Independent Test**: Provide a quote where a platform lumps delivery/platform/other fees into a combined charges figure while the other platform itemizes pure GST and separate fees; verify that combined charges are labeled accurately and pure GST is not inflated with non-tax fees.

**Acceptance Scenarios**:

1. **Given** a platform supplies separate amounts for delivery fee, platform fee, packaging fee, surge fee, and GST, **When** the quote is displayed, **Then** each amount appears in its corresponding row and `Taxes & GST` contains only tax amounts.
2. **Given** a platform supplies a combined "taxes & charges" figure without separating non-tax charges, **When** the quote is displayed, **Then** the combined amount is placed in a clearly labeled combined/other-charges row (or accompanied by a clear note) rather than presented solely as GST.

---

### User Story 3 - Explicit Notice for Unexplained Platform Discrepancies (Priority: P2)

Whenever a platform's reported final payable total still differs from the sum of its itemized components after accounting for all known fees, taxes, coupons, non-coupon discounts/waivers, and rounding, the system must explicitly surface that reconciliation difference to the user instead of silently displaying mismatched numbers.

**Why this priority**: Live food-delivery platforms occasionally return inconsistent or evolving bill line items (e.g., hidden membership credits, dynamic fee rules, or partial responses). Surfacing any residual difference preserves transparency and helps diagnose future data-format changes immediately.

**Independent Test**: Construct a quote whose itemized components intentionally differ from the reported final payable total by `₹5.00` with no matching discount/waiver/charge line; verify that the system flags the `₹5.00` unexplained difference in both human-readable and machine-readable outputs while still preserving the platform's authoritative final payable total for winner determination.

**Acceptance Scenarios**:

1. **Given** a platform quote has an unexplained difference greater than `₹0.05` between its itemized sum and reported final payable total, **When** the comparison is displayed in the terminal table or web UI, **Then** an explicit reconciliation adjustment/warning row is shown explaining the exact difference in INR.
2. **Given** a platform quote reconciles within `₹0.05` solely due to normal rupee rounding, **When** the comparison is displayed, **Then** the rounding adjustment is shown cleanly without triggering a discrepancy alarm.
3. **Given** a user requests machine-readable output, **When** the comparison result is returned, **Then** the structured breakdown includes exact reconciliation values (discounts/waivers, other/unclassified charges, rounding adjustment, and any unexplained discrepancy) so downstream interfaces can render accurate math.

---

### User Story 4 - Winner & Key-Edge Explanations Reflect True Net Costs (Priority: P2)

When the system declares a cheaper platform and explains why it won (for example, in the web summary or deal explanation), the explanation must reflect net effective fees and discounts — including non-coupon waivers/discounts and other charges — so it does not falsely claim one platform won on "Delivery" or "GST & platform fee" when a waiver or discount drove the actual savings.

**Why this priority**: In the Burger King example, Zomato appeared to have a `₹66.00` higher delivery fee and `₹14.99` higher platform fee while still being `₹4.49` cheaper overall. Without tracking net discounts/waivers and other charges, any "key edge" explanation gives nonsensical reasons for why Zomato won.

**Independent Test**: Compare two quotes where Platform A has higher gross delivery fee than Platform B but an automatic delivery waiver makes Platform A cheaper overall; verify that the winner explanation correctly cites the discount/waiver (and never claims an unexplained difference is the driver without saying so).

**Acceptance Scenarios**:

1. **Given** Zomato has a `₹66.00` gross delivery fee, a `₹63.74` automatic delivery waiver/discount, and wins by `₹4.49`, **When** the comparison explanation is generated, **Then** it attributes Zomato's competitiveness accurately using net costs and discounts rather than omitting the waiver.
2. **Given** either platform has a missing or incomplete item list, **When** determining the winner, **Then** existing safety rules still apply (no misleading winner declared).

---

### Edge Cases

- What if a platform returns **zero** for all optional fees and only returns item subtotal, GST, and final payable total? The itemized sum equals final payable with no extra clutter rows needed for zero-value adjustments.
- What if a platform applies **both** a manual coupon code **and** an automatic membership/delivery waiver (e.g., free delivery + `FLAT50`)? Both must be shown distinctly without double-counting the same discount against the final payable total.
- What if a platform reports a **gross fee** (strikethrough) alongside a **net fee** (e.g., Delivery Fee ₹66.00 crossed out → Free / ₹0.00)? The net payable amount must be used in the sum (or both gross and offsetting waiver must be shown explicitly so they net to ₹0.00).
- What if a rounding adjustment is **negative** (e.g., `₹102.02` rounded down to `₹102.00` → `−₹0.02`) vs. **positive** (`₹101.98` rounded up to `₹102.00` → `+₹0.02`)? Both signs must be supported and displayed accurately.
- What if a platform returns a combined "Taxes & Charges" figure alongside a separate GST figure? The non-GST portion must be attributed to the appropriate fee or other-charges line, never double-counted.
- What if the unexplained difference exceeds rounding tolerance? The platform's reported live final payable total remains the authoritative value for comparing platforms and computing savings, while the discrepancy is surfaced transparently.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every platform cost breakdown MUST distinguish between:
  - Item subtotal
  - Packaging fee
  - Delivery fee (net payable or explicitly offset by a labeled waiver/discount)
  - Surge/rain fee
  - Platform fee
  - Taxes & GST (tax amounts only when itemized)
  - Other / combined charges (when a platform bundles non-tax fees or does not break them out individually)
  - Manual coupon discount (with coupon code)
  - Automatic / non-coupon discounts & waivers (e.g., free delivery waiver, membership benefit, restaurant discount)
  - Rounding adjustment (positive or negative)
  - Authoritative final payable total
- **FR-002**: The system MUST compute the exact arithmetic difference between a platform's authoritative final payable total and the sum of its itemized components (`item subtotal + packaging + delivery + surge + platform + taxes/GST + other charges − coupon discount − other discounts/waivers + rounding adjustment`).
- **FR-003**: When a platform provides a gross fee with a corresponding waiver or free-delivery benefit (so the effective charge is lower or zero), the system MUST either record the net fee paid or record both the gross fee and the matching discount/waiver line so the column sums accurately to the final payable total.
- **FR-004**: When a platform bundles non-tax charges together with GST into a single combined charges line without itemizing them separately, the system MUST record that value as other/combined charges rather than mislabeling the entire amount as GST.
- **FR-005**: The system MUST allow signed rounding adjustments (positive or negative) so minor bill rounding (e.g., `±₹0.01` to `±₹0.99`) is represented explicitly instead of silently absorbed or ignored.
- **FR-006**: When an unexplained discrepancy remains between the itemized sum and the authoritative final payable total beyond zero, the system MUST expose that reconciliation difference explicitly in both machine-readable output and human-readable displays (marking minor rounding distinctly from larger unexplained discrepancies).
- **FR-007**: The system MUST continue to use the platform's authoritative reported final payable total when ranking options, determining the cheaper platform, and computing savings between Swiggy Food and Zomato.
- **FR-008**: Winner explanations and cost-difference summaries MUST include other/combined charges, automatic non-coupon discounts/waivers, and rounding/reconciliation adjustments when computing which component drove the price difference.
- **FR-009**: All monetary calculations MUST preserve exact decimal precision to two decimal places in INR with zero floating-point rounding drift.
- **FR-010**: Backward compatibility for existing structured comparison outputs MUST be preserved by defaulting newly introduced optional cost-breakdown fields to zero / empty when not applicable (so existing consumers and tests continue to work seamlessly).

### Key Entities

- **Cost Breakdown**: Complete itemized bill for one platform, capturing item subtotal, individual fee lines (packaging, delivery, surge, platform), taxes & GST, other/combined charges, applied manual coupon, automatic non-coupon discounts/waivers (with optional descriptive label), signed rounding adjustment, authoritative final payable total, and derived reconciliation difference.
- **Discount / Waiver**: Represents any non-coupon reduction applied automatically by the platform (such as membership free delivery, automatic delivery discount, or merchant discount), carrying an INR amount and a human-readable label when available.
- **Reconciliation Status / Delta**: Computed difference between the authoritative final payable total and the itemized arithmetic sum, distinguishing exact match, rounding-only adjustment, and unexplained discrepancy.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of rendered comparison tables (both terminal and web interfaces) satisfy `sum(displayed itemized rows) == Final Payable` to the exact paisa (`₹0.00` unexplained mismatch), including explicit adjustment lines when a platform's raw breakdown omits or bundles items.
- **SC-002**: Re-running the Burger King Crispy Veg Burger comparison scenario (and equivalent test fixtures with delivery waivers, bundled charges, and rounding) produces zero unexplained discrepancy above `₹0.00` and never displays an inflated GST figure (~36%) without clearly labeling bundled charges.
- **SC-003**: 100% of non-coupon automatic discounts/waivers and signed rounding adjustments are surfaced accurately in both human-readable comparison output and machine-readable JSON output.
- **SC-004**: Existing cost comparisons with exact itemized totals (no waivers, no bundled charges, no rounding) remain visually clean with no spurious zero-value adjustment noise.

## Assumptions

- Platforms' live reported final payable totals remain the single source of truth for actual checkout price and winner/savings determination.
- When a platform's response includes a separate `taxes` amount vs. `charges` amount, pure taxes belong in `Taxes & GST` and non-tax/combined charges belong in `Other / Combined Charges`.
- Exact labels for automatic discounts/waivers (e.g., "Free Delivery", "Gold Benefit", "Restaurant Discount") are displayed when reported by the platform, falling back to a clear generic label like "Automatic Discount / Waiver" when unnamed.
- This feature covers cost-breakdown accuracy, reconciliation, and transparent rendering across both the terminal CLI and the web UI, without changing read-only safety guarantees or placing orders.
