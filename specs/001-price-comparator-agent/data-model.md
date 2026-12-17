# Data Model: Cross-Platform Food Price Comparator Agent (`bhookh` Phase 1)

**Feature Branch**: `001-price-comparator-agent` | **Date**: 2026-12-18

All domain entities are defined as strongly-typed Pydantic v2 models (`src/bhookh/models/`), separating **Authentication & Platform Session** models (Milestone 1: `bhookh auth`) from **Comparison Domain** models (Milestone 2: Price Comparator Agent).

---

## 1. Authentication & Platform Configuration Models (`src/bhookh/auth/models.py`)

### `Platform` (StrEnum)
- `SWIGGY = "swiggy"`
- `ZOMATO = "zomato"`

### `PlatformEndpointConfig`
Static/overridable connection metadata for an official MCP server.
- `platform: Platform`
- `display_name: str` (`"Swiggy Food"`, `"Zomato"`)
- `mcp_url: HttpUrl` (`https://mcp.swiggy.com/food`, `https://mcp-server.zomato.com/mcp`)
- `default_scopes: list[str]` (default `["mcp:tools"]`)
- `redirect_uri_override: str | None` (optional override for Zomato whitelisted callback URI)
- `allow_loopback_callback: bool` (default `True`; falls back to manual callback URL paste if server rejects loopback)

### `StoredPlatformAuth`
Persisted per-platform record inside `~/.config/bhookh/tokens.json`.
- `platform: Platform`
- `server_url: str`
- `tokens: OAuthToken | None` (from `mcp.shared.auth`: `access_token`, `token_type`, `expires_in`, `scope`, `refresh_token`)
- `client_info: OAuthClientInformationFull | None` (from `mcp.shared.auth`: dynamic client registration `client_id`, `client_secret`, `redirect_uris`, etc.)
- `obtained_at: datetime | None` (UTC timestamp when `tokens` were stored; used to compute approximate expiry)
- `redirect_uri_used: str | None`

### `TokenStoreFile`
Root JSON schema persisted at `~/.config/bhookh/tokens.json` (mode `0600`).
- `version: Literal[1] = 1`
- `platforms: dict[Platform, StoredPlatformAuth]`

### `AuthStatus` (StrEnum) & `PlatformAuthReport`
Returned by `bhookh auth status` and `bhookh auth login` verification.
- `AuthStatus`: `CONNECTED`, `EXPIRED`, `NOT_CONFIGURED`, `UNREACHABLE`, `REDIRECT_REJECTED`
- `PlatformAuthReport`:
  - `platform: Platform`
  - `status: AuthStatus`
  - `mcp_url: str`
  - `has_refresh_token: bool`
  - `expires_at: datetime | None`
  - `saved_addresses_count: int | None` (populated when live verification succeeds)
  - `address_labels: list[str]` (disambiguated display names, e.g., `["Home — Prestige Shantiniketan", "Friends and Family — Lodha Belmondo"]`)
  - `addresses: list[DeliveryLocation]` (full structured saved addresses including `building_or_society`, `display_name`, `formatted_address`, `address_id`, `is_default`)
  - `detail: str | None` (human-readable diagnostic or action hint)

### State Transitions (`StoredPlatformAuth`)
```text
NOT_CONFIGURED --(bhookh auth login)--> CONNECTED
CONNECTED --(access_token expires, refresh_token valid)--> [auto-refresh via OAuthClientProvider] --> CONNECTED
CONNECTED --(refresh_token expired / 401 on refresh)--> EXPIRED
EXPIRED --(bhookh auth login)--> CONNECTED
CONNECTED / EXPIRED --(bhookh auth logout)--> NOT_CONFIGURED
```

---

## 2. Comparison Domain Models (`src/bhookh/models/comparison.py`)

### `QueryIntent` (StrEnum)
- `SPECIFIC_DISH = "specific_dish"` (User Story 1)
- `CRAVING_DISCOVERY = "craving_discovery"` (User Story 2)
- `MULTI_ITEM_MEAL = "multi_item_meal"` (User Story 3)
- `ORDER_ATTEMPT = "order_attempt"` (FR-010 read-only refusal path)

### `RequestedItem`
- `name: str` (non-empty)
- `quantity: int` (`>= 1`, default `1`)
- `variant_hint: str | None` (e.g., `"Half"`, `"Boneless"`, `"Medium"`)

### `QueryConstraints`
- `max_budget_inr: Decimal | None` (`> 0`)
- `dietary: Literal["veg", "non_veg", "any"] = "any"`
- `cuisine: str | None`
- `fast_delivery: bool = False`

### `FoodQuery`
Parsed representation of the user's natural-language input (FR-001, FR-003).
- `raw_query: str`
- `intent: QueryIntent`
- `restaurant_name: str | None`
- `items: list[RequestedItem]`
- `constraints: QueryConstraints`
- `address_hint: str | None` (e.g., `"Work"`, `"Office"`, `"Home"`)

### `DeliveryLocation`
- `platform: Platform`
- `address_id: str` (mapped from `id` or `address_id`)
- `label: str` (normalized in priority order: `addressTag` → `label` → `annotation` → `tag` → `addressCategory` → `type` → `name` → fallback `"Address <N>"`)
- `formatted_address: str` (mapped from `addressLine` → `location_name` → `address` → `formatted_address` → `address_line` → `""`)
- `building_or_society: str | None = None` (concise building, apartment, society, or tech-park name deterministically extracted from `formatted_address`)
- `display_name: str` (computed/populated human-readable identifier: `"<label> — <building_or_society>"` when `building_or_society` is present and distinct from `label`, otherwise `<label>`)
- `is_default: bool = False` (set `True` when `address_id == resolution.defaultAddressId`, or item-level `is_default`/`default` is truthy, or first address when no explicit default is signaled)

### `AddressSelectionResult` (`src/bhookh/mcp/addresses.py`)
Canonical outcome returned by deterministic address resolution (`resolve_delivery_location`):
- `selected: DeliveryLocation | None` (unambiguously resolved address, or `None` when none found or ambiguous)
- `ambiguous_candidates: list[DeliveryLocation]` (non-empty when `address_hint` matched 2+ distinct saved addresses)
- `warning: str | None` (human-readable fallback, missing-address, or disambiguation message)

### `AddressFetchResult` (`src/bhookh/mcp/addresses.py`)
Canonical result returned by the shared MCP saved-address fetcher used by both `auth/service.py` and `agent/nodes.py`:
- `tool_name: str | None` (MCP tool invoked, e.g., `get_addresses` or `get_saved_addresses_for_user`)
- `locations: list[DeliveryLocation]` (deduplicated across all fetched pages in server rank order)
- `total_reported: int | None` (from `pagination.total` or top-level `total`, if present)
- `pages_fetched: int` (`>= 0`)

### `CouponApplied`
- `code: str`
- `discount_inr: Decimal` (`>= 0`)
- `description: str | None`

### `LandedCostBreakdown`
Itemized checkout cost for one platform in INR (FR-006, FR-007).
- `item_subtotal_inr: Decimal` (`>= 0`)
- `packaging_fee_inr: Decimal` (`>= 0`)
- `delivery_fee_inr: Decimal` (`>= 0`, includes distance/surge/rain fee)
- `surge_fee_inr: Decimal` (`>= 0`, broken out when reported separately)
- `platform_fee_inr: Decimal` (`>= 0`)
- `taxes_gst_inr: Decimal` (`>= 0`)
- `coupon: CouponApplied | None`
- `final_payable_inr: Decimal` (`>= 0`)
- `nearby_threshold_offer: str | None` (optional note for ineligible higher-MOV coupon; never subtracted from `final_payable_inr`)

**Validation Rules**:
- All monetary values use `Decimal` rounded to 2 decimal places (`₹`).
- `final_payable_inr` MUST reflect the live platform cart total after applying `coupon` (if eligible); payment-instrument-specific discounts are excluded.

### `PlatformQuoteStatus` (StrEnum)
- `AVAILABLE = "available"`
- `NOT_LISTED = "not_listed"`
- `CLOSED = "closed"`
- `OUT_OF_STOCK = "out_of_stock"`
- `AUTH_REQUIRED = "auth_required"`
- `PLATFORM_ERROR = "platform_error"`

### `MatchedItemLine`
- `requested_name: str`
- `platform_item_name: str`
- `quantity: int` (`>= 1`)
- `unit_price_inr: Decimal`
- `variant: str | None`
- `is_veg: bool | None`
- `available: bool = True`
- `variant_mismatch_note: str | None` (MUST be set whenever portion/variant differs across platforms — FR-005, SC-004)

### `PlatformQuote`
Complete result from a single platform worker node.
- `platform: Platform`
- `status: PlatformQuoteStatus`
- `restaurant_name: str | None`
- `branch_locality: str | None`
- `rating: float | None`
- `distance_km: float | None`
- `eta_minutes: str | None` (e.g., `"25-30 mins"`)
- `items: list[MatchedItemLine]`
- `missing_items: list[str]` (FR-009 multi-item stockout visibility)
- `cost: LandedCostBreakdown | None`
- `status_reason: str | None` (required when `status != AVAILABLE`)

### `RestaurantComparison`
Paired cross-platform comparison for one restaurant option (FR-004, FR-008).
- `canonical_restaurant_name: str`
- `branch_locality: str | None`
- `swiggy: PlatformQuote`
- `zomato: PlatformQuote`
- `cheaper_platform: Platform | None` (`None` if tie or only one platform available)
- `savings_inr: Decimal | None` (`abs(swiggy.final - zomato.final)` when both available)
- `variant_mismatch_warnings: list[str]`

### `ComparisonResult`
Top-level output of the LangGraph comparator workflow (FR-008, FR-010, FR-011, FR-012, FR-013).
- `query: FoodQuery`
- `resolved_address_label: str | None` (disambiguated display name, e.g., `"Home — Prestige Shantiniketan"`)
- `resolved_addresses: dict[Platform, str]` (per-platform disambiguated display names so users can verify Swiggy vs. Zomato resolved to the same building/society)
- `comparisons: list[RestaurantComparison]`
- `clarification_needed: bool = False`
- `clarification_question: str | None`
- `read_only_refusal: str | None` (set when `intent == ORDER_ATTEMPT`)
- `partial_availability_notices: list[str]`
- `disclaimer: str` (mandatory point-in-time live estimate notice — FR-013)

---

## 3. LangGraph State Schema (`src/bhookh/agent/state.py`)

`ComparatorState` (TypedDict / Pydantic state for the fan-out/fan-in graph):
- `raw_query: str`
- `address_override: str | None` (label, building/society name, or address ID from `--address` / `/address`)
- `parsed_query: FoodQuery | None`
- `swiggy_quote: PlatformQuote | None` (written only by `swiggy_node`)
- `zomato_quote: PlatformQuote | None` (written only by `zomato_node`)
- `swiggy_candidates: list[PlatformQuote]` (for craving discovery)
- `zomato_candidates: list[PlatformQuote]` (for craving discovery)
- `swiggy_resolved_address: str | None` (written only by `swiggy_node`; `DeliveryLocation.display_name`)
- `zomato_resolved_address: str | None` (written only by `zomato_node`; `DeliveryLocation.display_name`)
- `swiggy_address_clarification: str | None` (written only by `swiggy_node` when `address_hint` matches 2+ Swiggy addresses)
- `zomato_address_clarification: str | None` (written only by `zomato_node` when `address_hint` matches 2+ Zomato addresses)
- `resolved_address_label: str | None` (backward-compatible merged display label)
- `result: ComparisonResult | None` (written by `synthesize_node`)
