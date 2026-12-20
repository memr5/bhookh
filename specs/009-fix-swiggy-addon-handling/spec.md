# Feature Specification: Fix Customizable Item Cart Lookup on Swiggy

**Feature Branch**: `009-fix-swiggy-addon-handling`

**Created**: 2026-12-20

**Status**: Implemented

**Input**: User description: "fix the issue" (Debugged issue: for queries such as "I want a BMT from Subway", the Swiggy lookup finds the restaurant and dish but fails to add customizable items to the cart because mandatory customization groups are not visible in plain-text menu summaries, cart rejection details are hidden behind a misleading empty-cart summary, and rejected items are misreported as out of stock.)

## Clarifications

### Session 2026-12-21

- Q: Should this fix use a prompting-only approach or surface Swiggy's hidden metadata? → A: A prompting-only approach was tried first (and successfully reclassified persistent failures as `platform_error`), but still failed live on `"I want a BMT from Subway"` because the worker could not see mandatory addon counts or hidden cart error codes. The final implemented approach surfaces Swiggy's structured customization rules and cart-rejection details alongside focused worker prompt rules.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Accurate Price Quotes for Customizable Dishes (Priority: P1)

When a user asks to compare prices for a customizable dish (such as a sandwich, wrap, or bowl that requires choosing options like bread, preparation style, vegetables, or sauces), the system locates the restaurant and dish, selects valid default no-extra-cost options for every mandatory customization group matching the chosen size/variant, successfully adds the item to the delivery cart, and returns the live landed price breakdown instead of failing or claiming the item is out of stock.

**Why this priority**: This directly fixes the core user-facing bug where popular chains like Subway return false "out of stock" results even though the restaurant is open and the dish is available for delivery.

**Independent Test**: Submit a price-comparison query for a customizable dish at an open restaurant (e.g., `"I want a BMT from Subway"`). Verify the Swiggy quote succeeds with status `available`, matches the requested restaurant and dish, lists a real landed cost breakdown (item subtotal, taxes/charges, delivery fee, and final payable total), and leaves the item in the cart.

**Acceptance Scenarios**:

1. **Given** a user requests a dish that is in stock and has mandatory customization groups for its selected size or variant, **When** the system looks up the dish on Swiggy, **Then** the system identifies all mandatory customization groups applicable to that variant, selects the minimum required number of valid options per group (preferring free/zero-cost default options), adds the item to the cart, and returns the live landed price breakdown.
2. **Given** a dish has separate mandatory customization groups for different sizes/variants (for example, 15cm vs. 30cm options), **When** the system chooses the default or requested variant, **Then** the system only selects customization options that belong to that chosen variant and satisfies each group's minimum and maximum selection limits.
3. **Given** the user explicitly specifies customization preferences in their query (for example, a size or dietary preference), **When** the system builds the cart item, **Then** the system honors the user's stated preferences while filling any remaining unspecified mandatory groups with valid free/default options.

---

### User Story 2 - Accurate Error Classification for Cart Rejections (Priority: P2)

When an in-stock dish cannot be added to the delivery cart because of a customization, validation, or platform rejection (rather than genuine unavailability), the system surfaces the underlying rejection reason to the comparison workflow and reports the quote as a platform error rather than falsely telling the user the dish is out of stock.

**Why this priority**: Misclassifying cart-validation rejections as "out of stock" misleads users into thinking a restaurant cannot fulfill their order when the real problem is an invalid or incomplete item configuration.

**Independent Test**: Simulate a platform cart update where the menu marks an item as in stock, the human-readable cart message reports an empty cart, and the underlying platform payload reports a validation/rejection failure (such as an invalid customization error). Verify the resulting quote reports a platform error with a clear reason reflecting the actual failure rather than `out_of_stock`.

**Acceptance Scenarios**:

1. **Given** a menu item is reported as in stock by the restaurant menu, **When** the delivery cart rejects the item with an error code or failure status despite returning a generic empty-cart text summary, **Then** the system surfaces the structured failure details and does not silently treat the cart as merely empty.
2. **Given** a cart update fails due to an invalid customization or other cart-validation rejection after retrying, **When** the final comparison quote is produced, **Then** the quote status is `platform_error` (not `out_of_stock`) and the reason accurately describes the cart rejection.
3. **Given** a restaurant genuinely reports an item as unavailable/out of stock in its menu or cart response, **When** the final comparison quote is produced, **Then** the quote status remains `out_of_stock`.

---

### User Story 3 - Visibility Into Customization Rules During Lookup (Priority: P3)

During menu and cart interactions on Swiggy, the lookup workflow receives the complete customization constraints (whether a group is mandatory, minimum and maximum selections allowed, and whether a cart update succeeded or failed) so it can make accurate decisions on the first attempt without guessing or making unnecessary retries.

**Why this priority**: Exposing the platform's authoritative rules prevents wasted retries, reduces latency, and ensures reliable behavior across customizable menus beyond Subway.

**Independent Test**: Run a lookup for a menu item whose structured data contains required customization counts and for a cart update that returns structured status details. Verify those constraints and status details are visible to the lookup decision step in full, while Zomato remains untouched.

**Acceptance Scenarios**:

1. **Given** a Swiggy menu response includes structured customization requirements (minimum and maximum selections per group), **When** the lookup inspects menu options, **Then** those requirements are preserved and available when constructing the cart item.
2. **Given** a Swiggy cart update response includes structured status information (success/failure flag, error code, or rejection message), **When** the lookup inspects the cart update result, **Then** the status information is preserved and available alongside the human-readable summary.

---

### Edge Cases

- **No zero-cost option exists in a mandatory group**: Pick the lowest-priced available valid option(s) up to the minimum required count and reflect the resulting live cost in the cart total.
- **Dish requires more than one option in a mandatory group**: Select the exact minimum required number of distinct valid options (without exceeding the maximum allowed).
- **Variant-specific addon groups share similar names**: Selections MUST match the active variant.
- **Single-platform failure isolation**: If Swiggy still fails to price a customizable item due to a platform rejection, Zomato's quote MUST still be returned normally.
- **Non-customizable dishes**: Dishes with no mandatory customization groups continue to work with zero extra selections.
- **Read-only safety preserved**: Surfacing richer menu and cart metadata MUST NOT expose any blocked order-placement, checkout, payment, or account-mutation capabilities.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST preserve authoritative customization requirements (including mandatory status, minimum selections, and maximum selections per group) when reading Swiggy restaurant menu details for price lookup.
- **FR-002**: System MUST preserve authoritative cart-update outcome details (including success/failure state, error codes, and rejection messages) whenever a Swiggy cart update returns structured status information alongside or instead of a plain-text summary.
- **FR-003**: System MUST treat a Swiggy cart update reporting failure or error codes as a failed update even if the accompanying plain-text message states that the cart was updated or is empty.
- **FR-004**: When adding a customizable dish to a delivery cart, the system MUST satisfy every mandatory customization group applicable to the selected variant by choosing valid options between the group's minimum and maximum selection limits.
- **FR-005**: When the user has not specified a choice for a mandatory customization group, the system MUST prefer valid zero-cost (free) default options, and if no zero-cost option exists, MUST choose the lowest-priced valid option(s) needed to meet the minimum requirement.
- **FR-006**: When the user has specified customization preferences (such as size, variant, or specific choices), the system MUST honor those preferences when selecting options for matching customization groups.
- **FR-007**: System MUST classify a quote as `platform_error` (with a clear reason describing the cart rejection) rather than `out_of_stock` whenever the item is listed as in stock on the menu and the cart update fails due to validation or customization rejection.
- **FR-008**: System MUST continue to classify genuinely unavailable menu items (or restaurants marked closed/unavailable) as `out_of_stock` (or `closed` / `not_listed` as appropriate).
- **FR-009**: System MUST maintain strict read-only safety: no order-placement, checkout-submission, payment, or account-mutation capabilities may be enabled or invoked.
- **FR-010**: System MUST maintain single-platform fault isolation so a failure on Swiggy does not prevent Zomato from returning a valid quote (and vice versa).

### Key Entities

- **Customizable Menu Item**: A dish offered by a restaurant that includes variant choices (e.g., size) and zero or more customization groups, each with stock status and pricing.
- **Customization Group**: A set of selectable options attached to a menu item or variant (e.g., bread, preparation, vegetables, sauces), defined by a group identifier, a minimum required selection count, a maximum allowed selection count, and available choices with prices.
- **Cart Update Outcome**: The authoritative result of attempting to place items into a delivery cart, capturing whether the update succeeded, any platform error code or rejection reason, and the resulting cart contents/pricing when successful.
- **Platform Quote Status**: The user-facing outcome of a single platform's lookup (`available`, `out_of_stock`, `closed`, `not_listed`, `auth_required`, or `platform_error`), paired with an accurate human-readable reason.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of verified test cases for customizable items with mandatory zero-cost customization groups (including `"I want a BMT from Subway"`) produce a valid `available` quote with a complete live landed-cost breakdown instead of a false `out_of_stock` result.
- **SC-002**: 100% of simulated cart-rejection scenarios where the item is in stock and the platform returns a rejection error code (despite an empty-cart text summary) are surfaced with the real error reason and classified as `platform_error`, with 0% misclassified as `out_of_stock`.
- **SC-003**: 0 regressions occur for non-customizable single-item, multi-item, and craving-discovery price-comparison tests.
- **SC-004**: 100% of existing read-only safety checks continue to pass, ensuring no blocked ordering, payment, or mutation actions are reachable.

## Assumptions

- The platform already distinguishes between mandatory and optional customization groups in its structured menu responses, and exposes success/failure status and error codes in its structured cart responses.
- When a user does not specify bread, sauce, preparation, or topping preferences, selecting valid free default options produces a faithful representative price quote for cross-platform comparison; users can adjust their preferred free customizations directly in the app cart before manually checking out.
- The fix applies to Swiggy's menu and cart lookup behavior without altering Zomato's existing lookup flow.
- Existing automated quality and read-only safety checks remain the baseline verification gates.
