# Feature Specification: Cross-Platform Food Price Comparator Agent (`bhookh` Phase 1)

**Feature Branch**: `001-price-comparator-agent`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "I am building an agentic food-ordering assistant called `bhookh`. Problem: Ordering food across platforms like Swiggy and Zomato creates friction—deciding what to eat, searching the same restaurant and dishes on both apps, calculating the true final price after fees and coupons, and placing the order takes too much manual effort. Long-Term Vision: A personal food assistant that learns my taste preferences, dietary habits, and budget to recommend meals, compare prices across platforms, and place orders on my behalf with approval. Phase 1 Scope (MVP): A read-only Cross-Platform Price Comparator Agent that accepts a natural-language craving, dish, or restaurant query, queries both Swiggy and Zomato via their official MCP servers, matches equivalent restaurants and menu items, and returns a transparent side-by-side breakdown of the true landed cost along with other metadata like ETA etc."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Compare a Specific Dish or Restaurant Across Platforms (Priority: P1)

A user already knows what they want to eat and enters a natural-language query naming a dish and/or restaurant (for example, "Compare Chicken Biryani from Meghana Foods" or "Margherita Pizza from Domino's"). `bhookh` searches both Swiggy and Zomato for the user's delivery address, matches the same restaurant and equivalent menu item (including portion size and variant), calculates the true landed cost on each platform after all fees, taxes, and the best eligible coupon, and presents a transparent side-by-side breakdown highlighting the cheaper option, total savings, and key metadata such as estimated delivery time (ETA) and rating.

**Why this priority**: Directly solves the core friction of manually searching two apps, adding items to both carts, testing coupons, and comparing checkout totals. Delivers immediate, standalone MVP value on its own.

**Independent Test**: Can be fully tested by submitting a specific restaurant-and-dish query (e.g., "Paneer Butter Masala from Empire Restaurant") and verifying that `bhookh` returns a side-by-side breakdown of item price, packaging, delivery fee, platform fee, taxes, best eligible coupon, final payable total, savings, and ETA for both Swiggy and Zomato without placing any order.

**Acceptance Scenarios**:

1. **Given** the user has connected Swiggy and Zomato accounts with a saved delivery address, **When** the user asks to compare a specific dish from a restaurant available on both platforms, **Then** `bhookh` returns a side-by-side comparison showing the matched restaurant and item, itemized cost breakdown (item price, packaging, delivery fee, platform fee, taxes/GST, best eligible coupon discount, final payable total), the cheaper platform with exact savings in ₹, and metadata (ETA, rating, availability).
2. **Given** a restaurant has slightly different naming or branch formatting on Swiggy vs. Zomato (e.g., "Meghana Foods - Koramangala" vs. "Meghana Foods (Koramangala 5th Block)"), **When** the user queries that restaurant, **Then** `bhookh` correctly pairs them as the same restaurant and presents a unified side-by-side comparison.
3. **Given** multiple coupons are available on a platform, **When** `bhookh` computes the landed cost, **Then** it applies the single best coupon eligible for the user's account and order value, displays the coupon name/discount applied, and reflects the net payable total.

---

### User Story 2 - Discover and Compare from a Natural-Language Craving (Priority: P2)

A user is undecided on a specific restaurant and enters an open-ended craving or constraint-based query (for example, "spicy Hyderabadi biryani under ₹350", "healthy veg bowl delivered fast", or "comforting hot ramen nearby"). `bhookh` interprets the craving and constraints (cuisine, dietary preference, budget, or delivery speed), discovers top relevant options across Swiggy and Zomato, matches equivalent restaurant-and-dish pairs available across both platforms, and presents a concise ranked comparison of the true landed cost and ETA so the user can quickly decide where to order.

**Why this priority**: Addresses the "deciding what to eat" friction described in the problem statement and makes the assistant genuinely useful for everyday cravings, not just known-restaurant lookups.

**Independent Test**: Can be fully tested by submitting an open-ended craving with constraints (e.g., "crispy masala dosa under ₹200") and verifying that `bhookh` returns relevant matched options across both platforms with full landed-cost breakdowns and ETA metadata respecting the stated constraints.

**Acceptance Scenarios**:

1. **Given** the user submits a craving query with dietary or budget constraints (e.g., "veg paneer tikka under ₹300"), **When** `bhookh` searches both platforms, **Then** it filters for relevant vegetarian options, computes true landed costs (not just menu base prices), and highlights options that fit within the user's budget alongside ETA and rating.
2. **Given** top matching restaurants for a craving include both cross-platform matches and strong single-platform options, **When** `bhookh` presents results, **Then** cross-platform matched options are shown side-by-side and any single-platform option is clearly labeled as available on only one platform.

---

### User Story 3 - Compare a Multi-Item Meal Order (Priority: P3)

A user wants to compare a full meal containing multiple items or quantities from a restaurant (for example, "1 Butter Chicken, 2 Garlic Naan, and 1 Gulab Jamun from Punjab Grill"). `bhookh` matches every requested item and quantity on both Swiggy and Zomato, computes the combined order-level landed cost (capturing order-value-dependent delivery fees, minimum-order coupon eligibility, and combined packaging/taxes), and presents both the itemized list and total side-by-side breakdown.

**Why this priority**: Many real food orders include multiple items, and coupon thresholds (e.g., "₹100 off above ₹499") and free-delivery thresholds often flip which platform is cheaper only at full-meal order values.

**Independent Test**: Can be fully tested by querying a 2-to-3 item meal from a single restaurant and verifying that quantities, item subtotals, combined taxes/fees, and order-value-dependent coupons are accurately reflected in the side-by-side totals.

**Acceptance Scenarios**:

1. **Given** the user requests multiple items with specific quantities from one restaurant, **When** `bhookh` compares both platforms, **Then** all matched items and quantities are itemized, and order-level fees, taxes, and minimum-order coupons are calculated on the combined subtotal.
2. **Given** one of the requested items in a multi-item meal is out of stock on one platform, **When** `bhookh` presents the comparison, **Then** it explicitly highlights the missing/unavailable item so the user does not mistake a lower total for an equivalent meal.

---

### User Story 4 - Manage Delivery Location and Partial Platform Availability (Priority: P4)

A user either wants to check prices for a different saved delivery address (e.g., "compare burgers near my Office address") or queries a restaurant/dish where one platform cannot fulfill the request (e.g., restaurant only listed on one platform, currently closed, out of stock, unserviceable at the address, or one platform is temporarily unreachable/unauthenticated). `bhookh` resolves the requested delivery location and handles partial availability gracefully without failing the entire comparison.

**Why this priority**: Real-world food delivery has frequent partial availability (exclusivity, branch closures, stockouts, session expirations, and home vs. work addresses). Graceful degradation ensures the assistant remains reliable and trustworthy.

**Independent Test**: Can be fully tested by (a) specifying an alternate saved address in a query and verifying pricing/ETA updates for that location, and (b) querying a single-platform restaurant or simulating one unavailable platform and verifying a complete breakdown is still returned for the available platform with a clear explanation for the gap.

**Acceptance Scenarios**:

1. **Given** the user has multiple saved delivery addresses (e.g., Home, Work), **When** the user specifies a location in the query (e.g., "deliver to Work"), **Then** `bhookh` resolves that saved address and fetches availability, delivery fees, and ETAs for that location.
2. **Given** a restaurant is listed on Zomato but not on Swiggy (or is currently closed on Swiggy), **When** the user asks to compare it, **Then** `bhookh` returns the full landed-cost breakdown and metadata for Zomato and clearly states that the restaurant is unavailable or closed on Swiggy.
3. **Given** one platform's user session has expired or the platform temporarily fails to respond, **When** the user submits a query, **Then** `bhookh` still returns the complete breakdown from the healthy platform and clearly informs the user why the other platform's data is missing (e.g., prompting re-authentication if needed).

---

### Edge Cases

- **Variant and portion mismatches**: When a dish exists on both platforms with different default portion sizes or mandatory customizations (e.g., "Half" vs. "Full", "Regular 7-inch" vs. "Medium 10-inch", "Bone-in" vs. "Boneless"), `bhookh` MUST match equivalent variants where available, or explicitly flag the difference rather than presenting a misleading price comparison.
- **Read-only boundary enforcement**: If the user asks `bhookh` to place an order, complete checkout, or pay (e.g., "Great, order the Swiggy one"), `bhookh` MUST decline, clearly state that Phase 1 is read-only and does not place orders, and retain the comparison summary.
- **Ambiguous queries**: When a query matches multiple distinct restaurants or dishes (e.g., multiple branches or similarly named items like "Veg Biryani" vs. "Paneer Dum Biryani"), `bhookh` MUST either present the top clearly labeled matches or ask a concise clarifying question.
- **No delivery address available**: When no default delivery address is set or resolvable on the user's connected accounts, `bhookh` MUST prompt the user to specify or select a delivery address before attempting price comparisons.
- **Dynamic fees and surge pricing**: When rain, high-demand surge fees, or distance fees are active on one or both platforms, `bhookh` MUST include them transparently in the landed cost breakdown rather than omitting them.
- **Coupon eligibility edge cases**: When a coupon is restricted to a specific payment method (e.g., a particular bank credit card) or requires a slightly higher minimum order value, `bhookh` MUST NOT silently assume ineligible discounts in the headline payable total; it may optionally note nearby threshold offers separately.
- **Both platforms unavailable or no results found**: When neither platform returns any matching serviceable restaurant or dish (e.g., late-night closures or unserviceable area), `bhookh` MUST clearly report that no serviceable options were found and suggest broadening the query or checking the delivery address.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST accept natural-language user queries covering specific restaurant-and-dish lookups, multi-item meal requests, and open-ended food cravings with optional constraints (budget, dietary preference, cuisine, or delivery speed).
- **FR-002**: System MUST query both Swiggy and Zomato for the user's active delivery address to retrieve live restaurant availability, menu items, pricing, fees, eligible offers, and delivery metadata.
- **FR-003**: System MUST resolve the user's delivery address from their saved addresses, allow specifying or switching to another saved address within a query, and prompt the user when no serviceable address can be resolved.
- **FR-004**: System MUST match equivalent restaurants across Swiggy and Zomato despite differences in naming, capitalization, punctuation, or branch suffixes, using restaurant identity, locality/distance, and menu consistency.
- **FR-005**: System MUST match equivalent menu items across matched restaurants—accounting for portion size, quantity, dietary type (veg/non-veg), and mandatory variants—and MUST explicitly flag any variant or portion mismatch rather than silently comparing unequal items.
- **FR-006**: System MUST compute and display a transparent, itemized landed cost breakdown for each platform consisting of: item subtotal (including quantities and variants), restaurant packaging charges, delivery fee (including applicable surge or distance fees), platform fee, taxes/GST, best eligible coupon/offer discount, and final payable total.
- **FR-007**: System MUST evaluate available offers and coupons eligible for the user's account and order value on each platform, apply the single best eligible discount to the landed cost, and clearly display the discount name/code and savings amount (or state when no coupon is eligible).
- **FR-008**: System MUST present a structured side-by-side comparison showing the full landed cost breakdown, the cheaper platform, the exact savings amount (in ₹), and decision metadata for each platform: estimated delivery time (ETA), restaurant rating, distance (when available), and current availability status.
- **FR-009**: System MUST support multi-item meal comparisons from a single restaurant, calculating combined item subtotals, order-level fees, taxes, and order-value-dependent coupon eligibility across all requested items and quantities, while flagging any item missing on one platform.
- **FR-010**: System MUST operate strictly in read-only mode during Phase 1: it MUST NOT place orders, submit checkouts, or initiate payments on either platform under any circumstances; if a user requests order placement, the system MUST decline and explain that Phase 1 supports comparison only.
- **FR-011**: System MUST degrade gracefully under partial availability: if a restaurant or dish is only on one platform, closed/out-of-stock on one platform, or if one platform fails to respond or requires re-authentication, the system MUST still return the full landed-cost breakdown for the available platform along with a clear explanation for the missing platform.
- **FR-012**: System MUST handle ambiguous queries by presenting clearly labeled candidate matches or asking a concise clarifying question rather than silently guessing among materially different restaurants or dishes.
- **FR-013**: System MUST indicate that displayed prices, fees, ETAs, and coupon eligibility are live point-in-time estimates that may change at final checkout on the respective platform.

### Key Entities

- **Food Query**: Represents the user's natural-language input parsed into query intent (specific restaurant/dish, multi-item meal, or open-ended craving), requested items and quantities, optional constraints (budget ceiling, dietary preference, cuisine, ETA preference), and optional delivery address override.
- **Delivery Location**: Represents a user's saved delivery address (label such as Home or Work, locality, and serviceability area) used to obtain accurate restaurant availability, delivery fees, and ETAs.
- **Restaurant Match**: Represents a canonical pairing of equivalent restaurant listings across Swiggy and Zomato (or a single-platform listing when exclusive), containing restaurant name, branch/locality, rating, distance, ETA, and open/serviceable status per platform.
- **Menu Item Match**: Represents a canonical pairing of equivalent menu items across matched restaurants, capturing item name, portion/variant, dietary classification (veg/non-veg), requested quantity, and match confidence or mismatch flags.
- **Landed Cost Breakdown**: Represents the itemized cost structure for one platform: item subtotal, packaging charges, delivery fee, platform fee, taxes/GST, applied coupon (identifier and discount amount), and final payable total in ₹.
- **Comparison Result**: Represents the final side-by-side output presented to the user, combining matched restaurants and items, per-platform Landed Cost Breakdowns, metadata (ETA, rating, availability), winning/cheaper platform summary with savings, partial-availability notices, and point-in-time estimate disclaimers.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For at least 95% of specific restaurant-and-dish queries where the restaurant is active on both platforms, users receive a complete side-by-side landed-cost comparison (including all fees, taxes, and best eligible coupon) in a single turn without manually opening either app.
- **SC-002**: Computed final payable totals match the actual live checkout total on Swiggy and Zomato within ±₹5 (or 1% rounding variance) for at least 95% of compared orders at the time of query.
- **SC-003**: Users receive complete comparison results within 15 seconds for 90% of single-restaurant queries and within 25 seconds for 90% of open-ended craving discovery queries.
- **SC-004**: Cross-platform restaurant and menu-item matching achieves at least 90% accuracy across common naming and branch-formatting variations, with 0% silent mismatches of incompatible portion sizes or variants (any mismatch is explicitly flagged).
- **SC-005**: 100% of interactions uphold the read-only guarantee—zero orders placed and zero payment flows initiated, including when users explicitly ask the assistant to place an order.
- **SC-006**: In 100% of partial-availability scenarios (single-platform exclusivity, branch closure, stockout, or one platform unavailable/unauthenticated), users still receive actionable landed-cost data from the available platform alongside a clear explanation of why the other platform is omitted.
- **SC-007**: Users reduce the time spent comparing prices across Swiggy and Zomato by at least 70% compared to manually searching both apps, applying coupons, and inspecting checkout screens.

## Assumptions

- **Platform Accounts & Authentication**: Users have active Swiggy and Zomato accounts with at least one saved delivery address and authenticate with each platform's official MCP server prior to querying (or re-authenticate when prompted upon session expiration).
- **Official Platform Integrations**: Swiggy and Zomato are accessed exclusively through their official MCP servers; the exact set of available pricing fields, coupons, and metadata is bounded by what those official integrations expose.
- **Phase 1 Scope Boundary**: Phase 1 is strictly limited to read-only food-delivery price and metadata comparison across Swiggy Food and Zomato. Order placement, payment execution, grocery/quick-commerce services (e.g., Instamart, Blinkit), dine-in bookings, and long-term taste/dietary/budget preference learning are explicitly out of scope for Phase 1 and deferred to subsequent phases.
- **Currency & Market**: All prices, fees, and savings are denominated in Indian Rupees (INR / ₹), matching Swiggy and Zomato's operating market.
- **Payment-Specific Offers**: Bank, wallet, or credit-card-specific discounts that require selecting a particular payment instrument are excluded from the default headline landed cost (though eligible general coupons and active account memberships such as Swiggy One or Zomato Gold are included when reflected by the platform).
- **Live Point-in-Time Estimates**: Pricing, surge fees, ETAs, and coupon availability fluctuate in real time; comparisons reflect live values at query time.
