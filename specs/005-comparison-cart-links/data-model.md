# Data Model: Cart Links in Final Comparison

**Feature**: `005-comparison-cart-links`
**Date**: 2026-12-19

## Entity Changes

### `PlatformQuote` (`src/bhookh/models/comparison.py`)

Extends the existing `PlatformQuote` Pydantic v2 model with one optional field:

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `cart_url` | `str \| None` | `None` | Validated direct cart or checkout URL for manual ordering on this platform (`None` when unavailable or not supplied by the platform). |

All existing fields (`platform`, `status`, `restaurant_name`, `branch_locality`, `rating`, `distance_km`, `eta_minutes`, `items`, `missing_items`, `cost`, `status_reason`) remain unchanged.

### Validation Rules (`validate_platform_cart_url` & `PlatformQuote` Model Validator)

1. **Availability Gate (FR-006)**:
   - If `PlatformQuote.status != PlatformQuoteStatus.AVAILABLE`, `cart_url` MUST be normalized to `None`, regardless of any input value.
2. **Whitespace & Empty Check (FR-005)**:
   - Leading/trailing whitespace is stripped. If empty, or if internal whitespace exists, `cart_url` MUST be normalized to `None`.
3. **Platform Scheme & Domain Allowlist (FR-005)**:
   - Parsed using `urllib.parse.urlparse`.
   - For `Platform.SWIGGY`:
     - `scheme == "https"` and lowercased hostname is `"swiggy.com"`, ends with `".swiggy.com"`, or equals `"swiggy.onelink.me"`; OR
     - `scheme == "swiggy"` with a non-empty `netloc` or `path`.
   - For `Platform.ZOMATO`:
     - `scheme == "https"` and lowercased hostname is `"zomato.com"`, ends with `".zomato.com"`, equals `"zoma.to"`, or equals `"zomato.onelink.me"`; OR
     - `scheme == "zomato"` with a non-empty `netloc` or `path`.
   - Any URL failing these checks (e.g., `http://`, `javascript:`, `file:`, `data:`, non-platform domains, cross-platform mismatch such as a Zomato URL on a Swiggy quote) MUST be normalized to `None`.

## Relationships & Propagation

```text
ComparisonResult
 └── comparisons: list[RestaurantComparison]
      ├── swiggy: PlatformQuote
      │    └── cart_url: str | None   (validated against Platform.SWIGGY)
      └── zomato: PlatformQuote
           └── cart_url: str | None   (validated against Platform.ZOMATO)
```

- **Specific Dish / Multi-Item Meal**: `PlatformWorkerOutput.primary_quote.cart_url` flows directly into `RestaurantComparison.swiggy` / `.zomato`.
- **Craving Discovery**: Each candidate `PlatformQuote` in `PlatformWorkerOutput.candidates` carries its own `cart_url`, preserved through `_pair_craving_candidates`. Single-platform placeholder quotes (`NOT_LISTED`) have `cart_url=None`.
- **Read-Only Refusal (`ORDER_ATTEMPT`)**: `ComparisonResult.comparisons` is `[]`, so no cart links are emitted.
