# Data Model: Mobile-First Price Comparison Web App

**Feature**: `007-price-comparison-pwa`
**Date**: 2026-12-20

All backend models use Pydantic v2 and reuse existing domain models from `bhookh.models.comparison` and `bhookh.auth.models` without duplicating schemas. All monetary values use `Decimal` (serialized as exact decimal strings in JSON).

## Backend Web DTOs (`src/bhookh/web/models.py`)

### `CompareFilters`

Optional structured quick-filter constraints selected via UI chips before submitting a search.

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `dietary` | `Literal["veg", "non_veg", "any"]` | default `"any"` | Appended to effective query text when not `"any"` |
| `max_budget_inr` | `Decimal \| None` | `gt=0`, optional | Quantized to 2 decimal places (`ROUND_HALF_UP`) |
| `fast_delivery` | `bool` | default `False` | Prioritizes low ETA when `True` |

### `CompareRequest`

Request body for `POST /api/compare`.

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `query` | `str` | `min_length=1` (trimmed) | Rejects empty / whitespace-only strings (`422`) |
| `address` | `str \| None` | optional (trimmed) | Saved delivery address selector (label, building, street substring, or ID) |
| `prior_context` | `str \| None` | optional (trimmed) | Previous query carried forward when replying to a clarification prompt |
| `filters` | `CompareFilters` | default `CompareFilters()` | Quick filter chip selections |

**Query composition rule**:
- Effective query combines `prior_context`, `query`, and any active `filters` constraints into one explicit natural-language string forwarded to `build_comparator_graph(...)`.
- Existing `parse_query_node` continues to parse the unified string into `FoodQuery`.

### `ProgressStage` (`StrEnum`)

Canonical transient streaming milestones for `POST /api/compare`:

- `parsing` — Understanding the query and constraints
- `checking_swiggy` — Querying Swiggy Food MCP server
- `checking_zomato` — Querying Zomato MCP server
- `synthesizing` — Comparing totals, coupons, and variant matches
- `completed` — Final `ComparisonResult` emitted
- `error` — Comparison failed before completion

### `CompareProgressEvent`

Payload serialized as JSON inside each SSE `data:` frame (with SSE `event:` set to `stage.value` or `"result"` / `"error"`).

| Field | Type | Notes |
|---|---|---|
| `event` | `Literal["progress", "result", "error"]` | Discriminator for client event handling |
| `stage` | `ProgressStage` | Current pipeline stage |
| `message` | `str` | Short human-readable progress or error message (secret-free) |
| `platform` | `Platform \| None` | Set for platform-specific progress updates (`"swiggy"` / `"zomato"`) |
| `platform_status` | `PlatformQuoteStatus \| None` | Set when a platform worker node completes |
| `result` | `ComparisonResult \| None` | Populated only when `event == "result"` |
| `retryable` | `bool` | Default `True`; signals whether the UI should offer one-tap retry on `error` |

### `PlatformStatusSummary`

Sanitized per-platform status view derived from `PlatformAuthReport`. **Never includes tokens, client secrets, or API keys.**

| Field | Type | Notes |
|---|---|---|
| `platform` | `Platform` | `"swiggy"` or `"zomato"` |
| `display_name` | `str` | `"Swiggy Food"` or `"Zomato"` |
| `status` | `AuthStatus` | `connected`, `expired`, `not_configured`, `unreachable`, `redirect_rejected` |
| `expires_at` | `datetime \| None` | Approximate UTC token expiry timestamp |
| `saved_addresses_count` | `int \| None` | Count of saved delivery locations |
| `addresses` | `list[DeliveryLocation]` | Full structured saved delivery locations |
| `detail` | `str \| None` | Diagnostic message or CLI login guidance |
| `login_command` | `str \| None` | e.g. `"bhookh auth login swiggy"` when `status` is `not_configured` or `expired` |

### `StatusResponse`

Response body for `GET /api/status` and `POST /api/status/refresh`.

| Field | Type | Notes |
|---|---|---|
| `platforms` | `list[PlatformStatusSummary]` | Ordered `[Swiggy Food, Zomato]` |
| `any_connected` | `bool` | `True` if at least one platform is `connected` |
| `cached` | `bool` | `True` when served from `SessionStatusCache`, `False` after a live refresh |
| `last_refreshed_at` | `datetime \| None` | UTC timestamp of the last live fetch |
| `refresh_warning` | `str \| None` | Set when manual refresh encountered a rate limit or partial failure |

## Reused Core Domain Entities

Defined in `bhookh.models.comparison` and `bhookh.auth.models` (read-only, unchanged):

- `ComparisonResult` — Top-level comparison output (`query`, `resolved_address_label`, `resolved_addresses`, `comparisons`, `clarification_needed`, `clarification_question`, `read_only_refusal`, `partial_availability_notices`, `disclaimer`).
- `RestaurantComparison` — Paired Swiggy/Zomato quotes (`canonical_restaurant_name`, `branch_locality`, `swiggy`, `zomato`, `cheaper_platform`, `savings_inr`, `variant_mismatch_warnings`).
- `PlatformQuote` — Single platform quote (`platform`, `status`, `restaurant_name`, `branch_locality`, `rating`, `distance_km`, `eta_minutes`, `items`, `missing_items`, `cost`, `cart_url`, `status_reason`).
- `LandedCostBreakdown` — Itemized INR fees (`item_subtotal_inr`, `packaging_fee_inr`, `delivery_fee_inr`, `surge_fee_inr`, `platform_fee_inr`, `taxes_gst_inr`, `coupon`, `final_payable_inr`, `nearby_threshold_offer`).
- `DeliveryLocation` — Saved delivery address (`platform`, `address_id`, `label`, `formatted_address`, `building_or_society`, `display_name`, `is_default`).
- `PlatformAuthReport` / `AuthStatus` / `Platform` — Local auth health models.

## Client-Side On-Device Storage (`localStorage`)

No server-side database is used (FR-016).

### Key: `bhookh.recent_searches.v1`

JSON array of up to **10** deduplicated entries (most recent first):

```json
[
  {
    "query": "Chicken Biryani from Meghana Foods",
    "filters": {
      "dietary": "any",
      "max_budget_inr": null,
      "fast_delivery": false
    },
    "timestamp": "2026-12-20T15:30:00Z"
  }
]
```

**Rules**:
- Deduplicated case-insensitively on `(trimmed query, filters)`.
- Capped at 10 entries; oldest entry evicted.
- Cleared immediately when user taps "Clear recent searches".
- **Never** stores OAuth tokens, API keys, or cached live comparison results.

### Key: `bhookh.selected_address.v1`

Optional string storing the user's last selected delivery address selector (label, building/society, or ID) so it persists conveniently on their device across reloads.
