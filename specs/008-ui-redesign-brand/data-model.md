# Data Model: Bhookh Brand Identity & Streamlined Phase 1 UI Redesign

**Branch**: `008-ui-redesign-brand` | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

This redesign introduces **no** backend database or Pydantic schema changes. All entities below are client-side view models and state structures derived deterministically from the existing API payloads (`ComparisonResult`, `RestaurantComparison`, `PlatformQuote`, `LandedCostBreakdown`, `CompareProgressEvent`, and `StatusResponse`).

## 1. Brand Identity ("Bowl Smile")

Design tokens and SVG asset parameters used across the header, favicon, manifest, and light/dark themes.

| Attribute | Light Theme | Dark Theme | Purpose |
|-----------|-------------|------------|---------|
| `--bg-page` | `#FAF6F0` (warm cream) | `#12100E` (warm obsidian) | Page backdrop |
| `--bg-surface` | `#FFFFFF` | `#1C1917` | Cards, dialogs, header |
| `--bg-surface-muted` | `#F4EFE8` | `#26221F` | Secondary wells, input fills |
| `--border` | `#E6DDD1` | `#342E2A` | Hairline dividers |
| `--text-primary` | `#1C1917` | `#F5F0E9` | Primary headings & totals |
| `--text-secondary` | `#5C534A` | `#BDB2A6` | Subtitles, metadata (`>= 4.5:1`) |
| `--brand-bowl` | `#C8552E` (terracotta) | `#E06B42` | Bowl Smile grin & accent |
| `--brand-steam` | `#E69A28` (saffron) | `#F4B044` | Steam curls & playful highlights |
| `--swiggy` / `--swiggy-ink` | `#FC8019` / `#B84D00` | `#FC8019` / `#FFA45B` | Swiggy button / accessible text |
| `--zomato` / `--zomato-ink` | `#E23744` / `#B91C2A` | `#E23744` / `#FF7B85` | Zomato button / accessible text |
| `--winner` / `--winner-ink` | `#158057` / `#0E5E3F` | `#22A874` / `#6CE3B2` | Neutral referee winner accent |

## 2. Exact Monetary Value (`MoneyPaise`)

Client-side exact decimal representation parsed from INR strings (e.g. `"365.50"` -> `36550n` or signed integer paise).

| Field | Type | Validation / Normalization |
|-------|------|---------------------------|
| `paise` | `number` (safe integer) or `bigint` | Parsed via regex `/^-?\d+(\.\d+)?$/`; 3rd decimal digit rounded half-up with carry propagation (`99.995` -> `100.00`). Negative zero (`-0.00`) normalized to `0`. |
| `formatted` | `string` | Indian digit grouping (`₹1,23,456.78`) via exported `formatINR(raw)`. Null/invalid returns `"—"`. |
| `isZero` | `boolean` | `paise === 0`. |
| `isPositive` | `boolean` | `paise > 0`. |

## 3. Live Race State (`LiveRaceState`)

Tracks parallel, order-independent comparison progress during `POST /api/compare`.

| Field | Type | Description |
|-------|------|-------------|
| `runKey` | `string` | Normalized key `${trimmedQuery.toLowerCase()}::${activeAddress \|\| ""}` used to suppress identical in-flight duplicates. |
| `phase` | `"idle" \| "parsing" \| "racing" \| "synthesizing" \| "done" \| "error"` | Overall run lifecycle. |
| `parsedSummary` | `string \| null` | Message from `parsing` event summarizing the interpreted craving. |
| `lanes` | `{ swiggy: PlatformLaneState, zomato: PlatformLaneState }` | Independent status per platform. |
| `startedAtMs` | `number` | Timestamp (`Date.now()`) when request started. |
| `elapsedSec` | `number` | Seconds elapsed; drives slow-wait reassurance at `>= 8s` and `>= 22s`. |
| `cueIndex` | `number` | Index into rotating lighthearted status cues. |
| `previousSnapshot` | `ComparisonResult \| null` | Prior displayed results restored if the user cancels. |
| `abortController` | `AbortController \| null` | Cancels the active SSE `fetch()`. |

### `PlatformLaneState`

| Field | Type | Mapping |
|-------|------|---------|
| `state` | `"waiting" \| "checking" \| "done"` | Visual lane state. Both flip to `"checking"` immediately once parsing completes. |
| `status` | `PlatformQuoteStatus \| null` | Raw backend status from `event.platform_status`. |
| `label` | `string` | Display label: `available` → `Cart ready`, `not_listed` → `Not listed`, `closed` → `Closed now`, `out_of_stock` → `Out of stock`, `auth_required` → `Sign in needed`, `platform_error` → `Temp error`. |

## 4. Comparison Card View Model (`ComparisonCardVM`)

Derived from a single `RestaurantComparison` object.

| Field | Type | Derivation Rule |
|-------|------|-----------------|
| `name` | `string` | `comparison.canonical_restaurant_name` |
| `locality` | `string \| null` | `comparison.branch_locality` |
| `outcome` | `"winner" \| "tie" \| "incomplete" \| "single"` | `"incomplete"` if either quote has `missing_items.length > 0` or any item with `available === false`; `"winner"` if both available & `cheaper_platform` set; `"tie"` if both available & `savings_inr == 0.00`; otherwise `"single"`. |
| `winnerPlatform` | `"swiggy" \| "zomato" \| null` | Only set when `outcome === "winner"`. |
| `savingsPaise` | `bigint \| null` | Exact `\|swiggyFinal - zomatoFinal\|` when both comparable. |
| `savingsPct` | `number \| null` | Integer-rounded percentage vs higher total when `outcome === "winner"`. |
| `foodEquivHint` | `string \| null` | Playful hint derived from `savingsPaise` (e.g., `≈ a cutting chai` / `≈ a masala dosa` / `≈ a full dessert`) shown only for clean wins above a small threshold (`>= ₹15`). |
| `keyEdgeText` | `string \| null` | Deterministic plain-language driver explaining the largest favorable fee/coupon delta (`Delivery`, `Coupon`, `Packaging`, `Surge`, `GST & platform fee`, or `Item price`) and explicitly mentioning any opposing fee delta `>= ₹10` (`1000` paise). |
| `duelShare` | `{ swiggyPct: number, zomatoPct: number } \| null` | Proportional bar lengths derived from both `final_payable_inr` values when both platforms are available. |
| `hoistedWarnings` | `string[]` | Deduplicated list combining `comparison.variant_mismatch_warnings`, missing items, and unavailable matched items—always rendered above collapsed item rows. |
| `sortKeys` | `{ savingsDesc: bigint, lowestTotalAsc: bigint, fastestEtaAsc: number }` | Used for instant client-side sorting (`Biggest savings`, `Lowest total`, `Fastest ETA`). |

## 5. Itemized Receipt Row (`ReceiptRowVM`)

Built from `swiggy.cost` and `zomato.cost` (`LandedCostBreakdown`).

| Row Label | Swiggy Source | Zomato Source | Display Rules |
|-----------|---------------|---------------|---------------|
| `Items` | `item_subtotal_inr` | `item_subtotal_inr` | Standard INR |
| `Packaging` | `packaging_fee_inr` | `packaging_fee_inr` | `—` if `0.00`; highlight delta `>= ₹10` |
| `Delivery` | `delivery_fee_inr` | `delivery_fee_inr` | `FREE` badge if `0.00`; highlight delta `>= ₹10` |
| `Surge / Rain` | `surge_fee_inr` | `surge_fee_inr` | `—` if `0.00`; omit row only if **both** are `0.00`; flag positive surge fee visibly |
| `GST & platform fee` | `taxes_gst_inr + platform_fee_inr` | `taxes_gst_inr + platform_fee_inr` | Exact paise sum; highlight delta `>= ₹10` |
| `Coupon` | `coupon.discount_inr` | `coupon.discount_inr` | Negative discount with `coupon.code` and optional `coupon.description`; `—` if none |
| `To pay` | `final_payable_inr` | `final_payable_inr` | Reconciled total row; lower total marked with neutral winner indicator |

### Reconciliation Rule

If `sum(items + packaging + delivery + surge + gst_and_platform - coupon)` differs from `final_payable_inr` by a non-zero rounding/bundle adjustment (rare live platform payload discrepancy), render a subtle `Rounding / other adjustment` row so every displayed column **always** adds up exactly to `To pay` (SC-003).

## 6. Address & Account Summary (`AddressAccountVM`)

Derived from `StatusResponse` (`GET /api/status` / `POST /api/status/refresh`) and `ComparisonResult.resolved_addresses`.

| Field | Type | Purpose |
|-------|------|---------|
| `mismatch` | `{ swiggy: string, zomato: string } \| null` | Populated when `resolved_addresses.swiggy` and `resolved_addresses.zomato` both exist and differ (case-insensitive trimmed compare). |
| `freshness` | `"live" \| "cached"` | Derived from `statusResponse.cached`. |
| `expiryLabel` | `string \| null` | Human-readable relative expiry from `platform.expires_at` (highlighting `< 2h` expiring soon or expired). |
| `loginCommand` | `string \| null` | `platform.login_command` shown with one-tap copy button when `not_configured`, `expired`, or expiring soon. |
| `alignAction` | `{ label: string, address: string } \| null` | Offered inside Delivery & Accounts when `mismatch` is present so the user can align both platforms to a shared selector in one tap. |
