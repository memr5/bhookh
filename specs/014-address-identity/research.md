# Research & Design Decisions: Address Identity & Per-Platform Selection

**Feature**: `014-address-identity` | **Date**: 2026-12-23

## Decision 1: Deterministic Badge Algorithm (Option C)

- **Decision**: Compute `DeliveryLocation.badge` deterministically from `(platform, address_id, building_or_society, label)` using Python stdlib `hashlib.blake2s(f"{platform.value}:{address_id}".encode("utf-8"), digest_size=4)` encoded in lowercase Crockford Base32 (`0123456789abcdefghjkmnpqrstvwxyz`). Extract a descriptive slug token (max 14 chars) from `building_or_society` (falling back to `label` if non-generic), dropping generic building/road suffixes (`apartments`, `apartment`, `residency`, `towers`, `tower`, `society`, `chs`, `layout`, `road`, `street`, `main`, `cross`, `phase`, `block`, `sector`, `enclave`, `heights`, `complex`, `gardens`, `garden`, `plaza`, `park`, `villas`, `villa`, `estates`, `estate`, `floor`, `wing`, `flat`, `home`, `work`, `other`, `friends`, `family`, `and`) when other tokens remain, selecting the longest remaining token (ties broken by last token). Format: `f"{slug}-{hash[:2]}"`; fallback when no descriptive token exists: `f"{'sw' if platform is Platform.SWIGGY else 'zm'}-{hash[:4]}"`. List-level collision guard widens colliding same-platform badges to 4 hash chars (`f"{slug}-{hash[:4]}"`).
- **Rationale**: Human-memorable, concise for mobile header pills and CLI tables, 100% invariant to platform list reordering, zero new dependencies, and visually unambiguous (Crockford Base32 omits `i`, `l`, `o`, `u`).
- **Alternatives considered**:
  - Positional index badges (`sw-1`, `sw-2`): Rejected because platform list order changes across fetches, breaking persisted selections and user muscle memory.
  - Raw native IDs in UI: Rejected because Swiggy/Zomato IDs can be long opaque numbers or UUIDs.
  - Pure hash badges (`sw-4k9p` always): Rejected as harder to scan visually than `shantiniketan-4k`.

## Decision 2: Missing Native IDs (`has_native_id` Flag)

- **Decision**: Track `has_native_id: bool = True` on `DeliveryLocation`. When an MCP payload omits `id`/`address_id`/`addressId`, set `has_native_id=False` and generate a deterministic non-positional hash placeholder (from `platform + formatted_address + label`, never list index `swiggy-0`) for local display only, while preventing `resolve_delivery_location` from treating it as a valid explicit `address_id` or passing a fabricated positional ID to MCP delivery tools (failing with an explicit warning if selected).
- **Rationale**: Eliminates Defect D9 (fabricating `swiggy-0` and sending it to MCP tools) while remaining resilient if a malformed plain-text fallback payload omits an ID.
- **Alternatives considered**:
  - Silently dropping records without native IDs during parsing: Could hide an address from `bhookh addresses` diagnostics; flagging `has_native_id=False` and rejecting it at lookup time is explicit and fail-fast (Constitution Principle II).

## Decision 3: Explicit Per-Platform Selector Accepts Native ID or Badge

- **Decision**: `resolve_delivery_location(locations, *, address_id=None, address_hint=None)` matches `address_id` against exact `loc.address_id` OR exact case-insensitive `loc.badge` (only when `loc.has_native_id` is `True`). If no match is found, it returns `selected=None`, `stale_address_id=True`, and an explicit platform-scoped warning (`"Saved <Platform> address no longer exists — please reselect."`) without ever falling back to default.
- **Rationale**: The Web UI always sends the native `address_id`, while CLI users (`--swiggy-address shantiniketan-4k` or `/address swiggy shantiniketan-4k`) naturally type the short badge shown in `bhookh addresses`. Handling both exact `address_id` and exact `badge` in one explicit code path avoids duplicating resolution logic in the CLI.
- **Alternatives considered**:
  - Pre-fetching addresses in the CLI to translate badge → ID before invoking the graph: Rejected because it adds an extra live MCP round-trip and duplicates resolution logic.

## Decision 4: Clean Break Across Schemas & Storage

- **Decision**: Remove `ComparisonResult.resolved_address_label`, replace `ComparisonResult.resolved_addresses: dict[Platform, str]` with `dict[Platform, ResolvedAddress]`, add `ComparisonResult.ambiguous_addresses: dict[Platform, list[DeliveryLocation]]`, remove `ComparatorState.resolved_address_label` and `_merge_address_label`, replace `CompareRequest.address` with `addresses: PlatformAddressSelection` + `address_hint: str | None`, and replace browser `localStorage` key with `bhookh.selected_addresses.v2` (`{swiggy, zomato, hint}`).
- **Rationale**: Single-user local application; clean break obeys Constitution Principle I (KISS/YAGNI) and Principle IV (delete obsolete compatibility shims).
- **Alternatives considered**:
  - Dual-field backward-compatibility shims: Rejected per finalized decision #2 and Constitution Principle I.
