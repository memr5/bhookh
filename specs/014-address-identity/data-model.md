# Data Model: Address Identity & Per-Platform Selection

**Feature**: `014-address-identity` | **Date**: 2026-12-23

All backend models use Pydantic v2 (`BaseModel`). Monetary fields are unaffected and continue using `Decimal`.

---

## 1. Domain & MCP Models

### `DeliveryLocation` (`src/bhookh/auth/models.py`)

Represents a saved delivery address retrieved from a platform's MCP server.

| Field | Type | Constraints / Default | Notes |
|-------|------|-----------------------|-------|
| `platform` | `Platform` | Required (`swiggy` \| `zomato`) | Owning platform |
| `address_id` | `str` | Required, `min_length=1` | Native platform address ID (never positional `swiggy-0` when `has_native_id=True`) |
| `label` | `str` | Required, `min_length=1` | User-assigned label (e.g., `"Home"`, `"Friends and Family"`) |
| `formatted_address` | `str` | Default `""` | Full human-readable street address |
| `building_or_society` | `str \| None` | Default `None` | Deterministically extracted building/society name |
| `display_name` | `str` | Default `""` | Populated by validator as `"<label> — <building>"` or `"<label>"`; list-level post-pass guarantees uniqueness per platform |
| `badge` | `str` | Default `""` | Deterministic Option C badge (`<slug>-<2-char-hash>` or `<sw\|zm>-<4-char-hash>`); populated by validator via `compute_address_badge()` and widened to 4-char hash on same-platform collision |
| `has_native_id` | `bool` | Default `True` | `False` when platform payload omitted a native address ID; records with `has_native_id=False` are rejected for explicit ID lookup and MCP calls |
| `is_default` | `bool` | Default `False` | Platform default indicator |

**Helper**: `compute_address_badge(platform: Platform, address_id: str, building_or_society: str | None = None, label: str = "", *, hash_len: int = 2) -> str`
- Crockford Base32 alphabet: `"0123456789abcdefghjkmnpqrstvwxyz"`
- Hash input: `f"{platform.value}:{address_id}".encode("utf-8")` via `hashlib.blake2s(..., digest_size=4)`
- Slug: longest lowercase alphanumeric token (`len >= 2`, containing at least one `[a-z]`) after dropping generic suffixes when other tokens remain; ties broken by last token; capped at 14 chars.
- Fallback (no descriptive token): `f"{'sw' if platform is Platform.SWIGGY else 'zm'}-{encoded[:4]}"`.

---

### `AddressSelectionResult` (`src/bhookh/mcp/addresses.py`)

Canonical outcome returned by `resolve_delivery_location(locations, *, address_id=None, address_hint=None)`.

| Field | Type | Constraints / Default | Notes |
|-------|------|-----------------------|-------|
| `selected` | `DeliveryLocation \| None` | Default `None` | Unambiguously resolved location, or `None` if empty, stale explicit ID, or ambiguous |
| `ambiguous_candidates` | `list[DeliveryLocation]` | Default `[]` | Populated when `address_hint` matched 2+ locations at the winning tier |
| `used_default` | `bool` | Default `False` | `True` when resolved via platform default (either no selector given or hint fallback) |
| `stale_address_id` | `bool` | Default `False` | `True` when explicit `address_id` matched no valid native-ID location |
| `warning` | `str \| None` | Default `None` | Explicit human-readable warning for stale ID, ambiguity, missing addresses, or hint fallback |

**Resolution Rules**:
1. If `locations` is empty → `selected=None`, `warning="No saved delivery addresses found..."`.
2. If `address_id` is non-empty (explicit platform selector — native ID or badge):
   - Match exact `loc.address_id.strip() == cleaned_id` OR `loc.badge.lower() == cleaned_id.lower()`, requiring `loc.has_native_id is True`.
   - If matched → `selected=match`, `used_default=False`.
   - If not matched → `selected=None`, `stale_address_id=True`, `warning="Saved <Platform> address '<cleaned_id>' no longer exists — please reselect."` (NEVER falls back to default).
3. Else if `address_hint` is non-empty:
   - Tier 1: Exact `badge` (case-insensitive) or exact `address_id` (case-insensitive)
   - Tier 2: Exact `display_name` or exact `building_or_society` (case-insensitive)
   - Tier 3: Substring `building_or_society` (case-insensitive)
   - Tier 4: Exact `label` (case-insensitive)
   - Tier 5: Substring `label`, `display_name`, or `formatted_address` (case-insensitive)
   - First non-empty tier: 1 match → `selected=matches[0]` (reject if `not has_native_id`); 2+ matches → `selected=None`, `ambiguous_candidates=matches`, `warning` listing `<badge>: <display_name>` choices.
   - 0 matches across all tiers → fall back to default valid location (`is_default`, else first with `has_native_id`), `used_default=True`, `warning=f"Address '{cleaned_hint}' not found; fell back to '{default_loc.display_name}' ({default_loc.badge})."`.
4. Else (neither provided):
   - Platform default (`is_default`, else first with `has_native_id`), `used_default=True`.

---

### `ResolvedAddress` (`src/bhookh/models/comparison.py`)

Structured per-platform resolved address included in `ComparisonResult`.

| Field | Type | Constraints / Default | Notes |
|-------|------|-----------------------|-------|
| `platform` | `Platform` | Required | `Platform.SWIGGY` or `Platform.ZOMATO` |
| `address_id` | `str` | Required, `min_length=1` | Native platform address ID used |
| `badge` | `str` | Required, `min_length=1` | Deterministic short badge |
| `label` | `str` | Required, `min_length=1` | Address label |
| `display_name` | `str` | Required, `min_length=1` | Platform-unique human-readable display name |
| `formatted_address` | `str` | Default `""` | Full street address |
| `used_default` | `bool` | Default `False` | `True` when platform default was used |
| `warning` | `str \| None` | Default `None` | Surfaced fallback warning (if any) |

---

### `ComparisonResult` (`src/bhookh/models/comparison.py`) — Clean Break

| Field | Type | Change | Notes |
|-------|------|--------|-------|
| `query` | `FoodQuery` | Unchanged | Parsed query |
| `resolved_address_label` | *(REMOVED)* | Deleted | Clean break (Defect D7) |
| `resolved_addresses` | `dict[Platform, ResolvedAddress]` | Replaced `dict[Platform, str]` | Per-platform structured resolved address metadata |
| `ambiguous_addresses` | `dict[Platform, list[DeliveryLocation]]` | Added (default `{}`) | Per-platform structured ambiguous candidates for interactive recovery |
| `comparisons` | `list[RestaurantComparison]` | Unchanged | Ranked comparisons |
| `clarification_needed` | `bool` | Unchanged | `True` on query ambiguity, address ambiguity, or stale explicit ID |
| `clarification_question` | `str \| None` | Unchanged | Human-readable clarification prompt |
| `read_only_refusal` | `str \| None` | Unchanged | Phase 1 read-only refusal |
| `partial_availability_notices` | `list[str]` | Unchanged | Platform degradation notices |
| `disclaimer` | `str` | Unchanged | Mandatory disclaimer |

---

## 2. Agent State & Worker Models

### `ComparatorState` (`src/bhookh/agent/state.py`) — Clean Break

Removes `address_override`, `resolved_address_label`, and `_merge_address_label`. Parallel nodes write to strictly disjoint keys:

| Key | Type | Owner |
|-----|------|-------|
| `raw_query` | `str` | Initial input |
| `swiggy_address_id` | `str \| None` | Initial input (explicit Swiggy native ID or badge) |
| `zomato_address_id` | `str \| None` | Initial input (explicit Zomato native ID or badge) |
| `address_hint_override` | `str \| None` | Initial input (Web custom selector or CLI `--address`) |
| `parsed_query` | `FoodQuery \| None` | `parse_query_node` |
| `swiggy_quote` | `PlatformQuote \| None` | `swiggy_node` |
| `zomato_quote` | `PlatformQuote \| None` | `zomato_node` |
| `swiggy_candidates` | `list[PlatformQuote]` | `swiggy_node` |
| `zomato_candidates` | `list[PlatformQuote]` | `zomato_node` |
| `swiggy_resolved_address` | `ResolvedAddress \| None` | `swiggy_node` |
| `zomato_resolved_address` | `ResolvedAddress \| None` | `zomato_node` |
| `swiggy_ambiguous_addresses` | `list[DeliveryLocation]` | `swiggy_node` |
| `zomato_ambiguous_addresses` | `list[DeliveryLocation]` | `zomato_node` |
| `swiggy_address_clarification` | `str \| None` | `swiggy_node` |
| `zomato_address_clarification` | `str \| None` | `zomato_node` |
| `result` | `ComparisonResult \| None` | `synthesize_node` |

### `PlatformWorkerOutput` (`src/bhookh/agent/nodes.py`) — Clean Break

| Field | Type | Default | Notes |
|-------|------|---------|-------|
| `resolved_address` | `ResolvedAddress \| None` | `None` | Replaces `resolved_address_label: str \| None` |
| `ambiguous_addresses` | `list[DeliveryLocation]` | `[]` | Populated when hint matched 2+ locations |
| `address_clarification` | `str \| None` | `None` | Populated on ambiguity or stale explicit ID |
| `primary_quote` | `PlatformQuote \| None` | `None` | Primary platform quote |
| `candidates` | `list[PlatformQuote]` | `[]` | Craving discovery candidates |

**Fetcher signature**: `PlatformFetcherFn = Callable[[Platform, FoodQuery, str | None, str | None], Awaitable[PlatformWorkerOutput]]` receiving `(platform, parsed_query, explicit_address_id, address_hint)`.

---

## 3. Web API & Browser Storage Models

### `PlatformAddressSelection` & `CompareRequest` (`src/bhookh/web/models.py`) — Clean Break

| Model / Field | Type | Constraints / Default | Notes |
|---------------|------|-----------------------|-------|
| `PlatformAddressSelection.swiggy` | `str \| None` | Default `None`; whitespace trimmed to `None` | Explicit Swiggy native address ID (or badge) |
| `PlatformAddressSelection.zomato` | `str \| None` | Default `None`; whitespace trimmed to `None` | Explicit Zomato native address ID (or badge) |
| `CompareRequest.query` | `str` | Required, `min_length=1`, non-blank | Natural-language query |
| `CompareRequest.addresses` | `PlatformAddressSelection` | Default empty `PlatformAddressSelection()` | Replaces `CompareRequest.address` |
| `CompareRequest.address_hint` | `str \| None` | Default `None`; whitespace trimmed to `None` | Custom address selector box value |
| `CompareRequest.prior_context` | `str \| None` | Default `None`; whitespace trimmed to `None` | Clarification carry-forward |
| `CompareRequest.filters` | `CompareFilters` | Default `CompareFilters()` | Quick filters |

### Browser `localStorage` (`src/bhookh/web/static/app.js`) — Clean Break

- Key: `bhookh.selected_addresses.v2`
- Value: JSON object `{"swiggy": "<address_id>" | null, "zomato": "<address_id>" | null, "hint": "<text>" | null}`
- Validation on load: Any missing, non-object, or malformed value resets cleanly to `{"swiggy": null, "zomato": null, "hint": null}` (no v1 migration).
- Mode invariant:
  - Selecting a saved address card on `platform` sets `addresses[platform] = a.address_id` and `addresses.hint = null`.
  - Selecting `"Platform default"` on `platform` sets `addresses[platform] = null` and `addresses.hint = null`.
  - Submitting `#custom-address-form` sets `addresses = { swiggy: null, zomato: null, hint: trimmedValue }`.
