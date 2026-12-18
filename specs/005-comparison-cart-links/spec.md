# Feature Specification: Cart Links in Final Comparison

**Feature Branch**: `005-comparison-cart-links`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Feature:  Cart links in the final comparison for both of the apps
- This will help the user to go to the respective apps and place the order manually"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Open Cart Links from Final Comparison (Priority: P1)

After comparing a dish or meal across Swiggy Food and Zomato, the user sees a direct cart or checkout link for each app right inside the final comparison view so they can immediately jump to their preferred app and place the order manually.

**Why this priority**: This is the core value of the feature—bridging the gap between seeing which app is cheaper and actually completing the order manually without having to re-search the restaurant and rebuild the cart.

**Independent Test**: Run a price comparison where both Swiggy Food and Zomato return available quotes with cart links, and verify that both apps' cart links are clearly displayed in the final comparison output and can be clicked or copied to open the respective app's cart without placing an order.

**Acceptance Scenarios**:

1. **Given** a completed comparison where both Swiggy Food and Zomato have available quotes with cart links, **When** the final comparison is displayed to the user, **Then** the output includes a clearly labeled cart link for Swiggy Food and a clearly labeled cart link for Zomato.
2. **Given** the final comparison displaying cart links for both apps, **When** the user opens either link, **Then** the user is taken to the corresponding app's cart or checkout view to review items and place the order manually, and no order is placed automatically.
3. **Given** a user viewing the comparison in an environment that does not support clickable terminal links, **When** the final comparison is displayed, **Then** the full URL for each available cart link is still visible and copyable.

---

### User Story 2 - Handle Unavailable Platforms and Missing Cart Links Gracefully (Priority: P2)

When only one app has the requested restaurant or items available, or when an app returns a valid price quote without providing a direct cart link, the user still receives the complete comparison with whatever valid link is available and clear feedback for the other app.

**Why this priority**: Real-world food delivery comparisons frequently encounter single-platform availability (closed restaurant, not listed, out of stock, or expired sign-in) or partial metadata from a platform; graceful handling prevents broken links and preserves trust.

**Independent Test**: Run a comparison where one platform is unavailable (e.g., closed or not listed) and another where a platform returns an available quote without a cart link; verify that available links are displayed normally, unavailable platforms show no link, and missing links are communicated clearly without fabricating URLs.

**Acceptance Scenarios**:

1. **Given** a comparison where Swiggy Food is available with a cart link and Zomato is unavailable (closed, not listed, out of stock, unauthenticated, or errored), **When** the final comparison is displayed, **Then** Swiggy Food's cart link is shown and Zomato's cart link slot shows an unavailable indicator with no link.
2. **Given** a comparison where an app returns an available quote and prepared cart but does not supply a direct cart link, **When** the final comparison is displayed, **Then** the comparison completes normally and informs the user that no direct link was provided and they can open the app manually to check out.
3. **Given** a multi-item meal comparison where one app is missing a requested item, **When** the final comparison is displayed, **Then** any cart link for that app remains accompanied by the existing missing-item warning so the user knows the cart is partial before opening it.

---

### User Story 3 - Include Cart Links in Structured Machine-Readable Output (Priority: P3)

Users or scripts requesting structured machine-readable comparison output receive each platform's cart link as a dedicated field alongside the quote details so links can be opened, shared, or processed programmatically.

**Why this priority**: The tool supports both human-readable and machine-readable comparison outputs; exposing cart links in structured output ensures parity across both consumption modes.

**Independent Test**: Run a comparison requesting machine-readable output and verify that each platform's quote includes a dedicated cart link field populated with the valid URL when available and null when unavailable.

**Acceptance Scenarios**:

1. **Given** a comparison where both platforms provide valid cart links, **When** machine-readable output is requested, **Then** each platform's quote object contains its respective cart link URL in a dedicated field.
2. **Given** a comparison where a platform is unavailable or has no cart link, **When** machine-readable output is requested, **Then** that platform's cart link field is explicitly null rather than containing placeholder text.

---

### Edge Cases

- **Multiple restaurant comparisons in one result**: When a discovery query returns multiple restaurant options, each restaurant comparison displays its own Swiggy Food and Zomato cart links; if an app only retains one active cart at a time, the user is not misled into thinking all listed carts remain simultaneously populated.
- **Malformed or untrusted URLs**: If a platform returns an empty string, malformed URL, or link pointing outside the expected platform's web or app destinations, the system rejects it and treats the cart link as unavailable rather than displaying a broken or unsafe link.
- **Long URLs in narrow terminals**: Long checkout URLs that wrap across lines in narrow terminal widths must remain usable (clickable where supported and cleanly copyable without losing characters).
- **Refused order-placement requests**: When a user asks the tool to place an order directly and the request is refused under read-only mode, no cart links are fabricated or shown.
- **Price or coupon drift after comparison**: Because cart links open live app carts, prices, fees, or coupon eligibility may change before the user completes checkout; the existing live point-in-time estimate disclaimer continues to apply.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST capture a direct cart or checkout link for Swiggy Food and for Zomato whenever a platform produces an available quote and supplies a valid cart link.
- **FR-002**: The system MUST display the cart link for each available platform in the final human-readable comparison output, clearly associated with Swiggy Food or Zomato.
- **FR-003**: The system MUST present cart links in human-readable output so users can both click them directly (where supported by their terminal) and view or copy the full URL when clickable links are not supported.
- **FR-004**: The system MUST include each platform's cart link as a dedicated field in structured machine-readable comparison output, set to null when no valid link is available.
- **FR-005**: The system MUST validate captured cart links and MUST NOT fabricate, guess, or display malformed, empty, or non-platform URLs.
- **FR-006**: When a platform quote is unavailable (closed, not listed, out of stock, authentication required, or platform error), the system MUST omit the cart link for that platform while still displaying any valid cart link for the other platform.
- **FR-007**: When a platform returns an available quote without a direct cart link, the system MUST still render the complete price comparison and clearly indicate that no direct link was returned so the user knows to open the app manually.
- **FR-008**: Surfacing cart links MUST preserve strict read-only safety: the system MUST NEVER place an order, submit checkout, or initiate payment on the user's behalf.
- **FR-009**: When a comparison result contains multiple restaurant comparisons, the system MUST associate each cart link with its specific restaurant and platform so users cannot confuse links across restaurants.

### Key Entities *(include if feature involves data)*

- **Platform Quote**: The availability, matched items, and landed-cost result for one restaurant on a single platform (Swiggy Food or Zomato), extended to include an optional **Cart Link** representing the direct cart or checkout destination for manual ordering.
- **Restaurant Comparison**: The side-by-side comparison for a single restaurant across Swiggy Food and Zomato, surfacing both platforms' quotes and their respective cart links together.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In 100% of comparisons where both Swiggy Food and Zomato return available quotes with valid cart links, both cart links appear in the final comparison output without requiring any follow-up command.
- **SC-002**: Users can move from viewing the final price comparison to opening their chosen app's cart in a single action (one click or one copy-paste) in under 10 seconds.
- **SC-003**: 100% of comparisons where one platform is unavailable or omits a cart link still complete cleanly and surface the other platform's valid cart link with zero errors or fabricated URLs.
- **SC-004**: 100% of structured machine-readable comparison outputs expose a consistent per-platform cart link field so downstream scripts do not need to parse human-readable text.
- **SC-005**: 0% of comparisons initiate automatic order placement or payment; manual checkout in the Swiggy Food or Zomato app remains 100% user-initiated.

## Assumptions

- Both Swiggy Food and Zomato may return a direct cart or checkout URL as part of their cart preparation or quote retrieval flow, though availability of that URL may vary by platform or restaurant; when absent, graceful fallback messaging is sufficient.
- Users have the Swiggy Food and/or Zomato mobile app or web browser available on their device to open the link and complete checkout manually using their own signed-in session.
- Existing delivery address resolution, price breakdown calculation, coupon application, and read-only safety boundaries remain unchanged; this feature only adds cart links to the final comparison output.
- Opening a cart link in the browser or mobile app is a manual user action outside the tool's control; the tool does not track whether the user ultimately completes the order.
