# Feature Specification: Address Identity & Per-Platform Selection

**Feature Branch**: `address-identity`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Phase 1 address identity and per-platform delivery address selection across Swiggy Food and Zomato: deterministic stable short badges backed by native platform address identifiers, independent per-platform saved address selection alongside a custom address selector, preserved resolution precedence (explicit platform ID > custom/CLI hint > in-query hint > platform default), partial selection using platform default for the unselected platform, zero silent fallbacks on stale explicit IDs, surfaced fallback warnings and structured interactive ambiguity recovery, and full parity across Web UI and CLI with a clean break (no legacy compatibility shims)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Unique Address Identity & Reliable Resolution (Priority: P1)

A user has multiple saved delivery addresses on Swiggy Food and Zomato — including several addresses that share the same label (such as multiple "Friends and Family" or "Home" entries) or similar building names. Every saved address is assigned a deterministic, human-readable short badge (for example, `shantiniketan-4k` or `belmondo-7m`) backed by that platform's native address identifier. When a comparison runs, each platform resolves its target delivery address independently using a strict precedence order, refuses to silently fall back when an explicitly chosen address no longer exists, and always reports the exact resolved address and any fallback warning.

**Why this priority**: Accurate per-platform address identity and non-silent resolution are the foundation for every price comparison. If either platform silently prices against the wrong address or drops disambiguation information, the entire comparison is misleading.

**Independent Test**: Can be fully tested by feeding saved address lists (including duplicate labels, identical building names, missing native IDs, stale explicit IDs, ambiguous hints, and unmatched hints) into the address identity and resolution workflow and verifying deterministic badges, unique display names, exact resolution outcomes, surfaced warnings, and structured candidate lists.

**Acceptance Scenarios**:

1. **Given** a platform returns multiple saved addresses sharing the label `"Friends and Family"` in different buildings, **When** the saved addresses are processed, **Then** each address receives a distinct, deterministic short badge derived from its platform, native address identifier, and building/locality name (never its list position), and each address has a unique human-readable display name.
2. **Given** two saved addresses on the same platform share both the same label and the same extracted building name, **When** their display names are constructed, **Then** they are disambiguated so no two addresses on the same platform present identical display names.
3. **Given** a user selects an explicit native address identifier for Swiggy Food and leaves Zomato unselected, **When** a comparison runs, **Then** Swiggy Food uses that exact saved address and Zomato uses its platform default, and the comparison result reports both platforms' resolved addresses independently.
4. **Given** a user previously selected an explicit address identifier that has since been deleted from the platform, **When** a comparison runs, **Then** that platform does NOT silently fall back to its default address; instead, the system requests reselection with a clear message identifying the platform.
5. **Given** a user provides a free-text address hint that matches no saved address on one platform, **When** that platform falls back to its platform default, **Then** the fallback warning is preserved and surfaced alongside the resolved address rather than silently discarded.
6. **Given** a user provides a free-text address hint (or an in-query address mention) that matches two or more saved addresses on a platform, **When** resolution runs, **Then** the system returns the structured list of matching candidate addresses (including each candidate's badge, display name, and native identifier) along with a clarification prompt instead of silently picking the first match.
7. **Given** both an explicit platform address selection and an in-query address hint are present, **When** resolution runs, **Then** precedence is strictly preserved: explicit platform address selection > explicit custom/CLI hint > in-query address hint > platform default.
8. **Given** a platform returns an address record without a native platform address identifier, **When** the record is processed, **Then** the system never fabricates a positional identifier to send back to the platform's delivery lookup.

---

### User Story 2 - Independent Per-Platform Selection & Interactive Disambiguation in the Web App (Priority: P2)

A user opens the web application to compare prices across Swiggy Food and Zomato. In the delivery address sheet, they see separate saved-address sections for Swiggy Food and Zomato (each with a "Platform default" option and individual address cards displaying the stable badge, label/building title, and full address), plus the custom address selector box. Selecting an address highlights only that exact saved address (never sibling cards sharing the same label), lets them configure both platforms in one visit, and clearly reflects their choices in the header and results bar. If a query or custom hint is ambiguous, the user can click the exact intended address directly inside the clarification card to re-run immediately.

**Why this priority**: The web application is the primary visual interface where users encounter duplicate-label highlighting bugs, broken cross-platform string sharing, hidden single-platform results, and dead-end ambiguity prompts.

**Independent Test**: Can be fully tested by loading the web app with multi-address Swiggy and Zomato fixtures, selecting per-platform cards, submitting a custom hint, triggering an ambiguous comparison, and verifying exact single-card highlighting, request payloads, header summary, two-platform results bar, warning display, and one-click ambiguity recovery.

**Acceptance Scenarios**:

1. **Given** Swiggy Food has three addresses labeled `"Friends and Family"`, **When** the user selects one of them in the address sheet, **Then** only that single card is highlighted as active, the sheet stays open so the user can also choose a Zomato address (or leave Zomato on "Platform default"), and any previously active custom hint is cleared.
2. **Given** the user selects a Swiggy address (`shantiniketan-4k`) and leaves Zomato on "Platform default", **When** they close the sheet and run a comparison, **Then** the header displays both platforms' active selection concisely (e.g., `Swiggy: shantiniketan-4k · Zomato: Default`), the comparison request sends the exact Swiggy native identifier and `null` for Zomato, and the results bar displays both Swiggy's and Zomato's resolved addresses with their badges.
3. **Given** the user submits a free-text value in the custom address selector box, **When** they submit the form, **Then** explicit per-platform selections are cleared so the custom hint applies immediately to both platforms, and the header indicates the active custom hint.
4. **Given** a comparison returns a fallback warning on one platform (e.g., a custom hint matched Swiggy but fell back to default on Zomato), **When** the results render, **Then** the results bar visibly displays both resolved addresses and surfaces the warning for the affected platform.
5. **Given** a comparison returns structured ambiguous address candidates for one or both platforms, **When** the clarification card renders, **Then** clickable address cards (showing badge, display name, and full address) appear for each ambiguous platform; clicking a candidate selects that platform's exact native address identifier and immediately re-runs the comparison.
6. **Given** the user has explicitly selected saved addresses on both Swiggy Food and Zomato that have different labels (e.g., `"Home"` on Swiggy and `"Friends and Family"` on Zomato), **When** viewing the app, **Then** no false mismatch warning banner is shown and no cross-platform label-copying button exists.

---

### User Story 3 - CLI Badge Visibility & Per-Platform Address Targeting (Priority: P3)

A terminal user inspects their saved addresses and runs one-shot comparisons or interactive chat sessions. The saved-address listing shows each address's stable short badge so the user can reference any address cleanly without copying long opaque IDs. Both one-shot comparison and interactive chat allow targeting Swiggy Food and Zomato independently by badge or native ID alongside the shared free-text selector, and comparison output displays both platforms' resolved addresses (with badges) and any fallback warnings.

**Why this priority**: CLI parity ensures power users and scripts benefit from the same unambiguous identity model and non-silent warnings without needing to guess building substrings or copy raw platform IDs.

**Independent Test**: Can be fully tested by invoking the saved-address listing, one-shot compare command (both human-readable and JSON output), and interactive chat address commands against mocked platform data and verifying badge display, per-platform targeting, clearing, and two-platform resolved address rendering.

**Acceptance Scenarios**:

1. **Given** authenticated Swiggy Food and Zomato accounts with saved addresses, **When** the user runs the saved-addresses command, **Then** the table includes a `Badge` column displaying each address's deterministic short badge alongside platform, label, building/society, full address, default indicator, and native ID, and JSON output includes the badge on every address.
2. **Given** a user runs a one-shot comparison with separate Swiggy and Zomato address flags (accepting either a badge or native address ID), **When** the comparison executes, **Then** each platform resolves its own explicit address independently (leaving an omitted platform to use the shared hint, in-query hint, or platform default according to standard precedence).
3. **Given** a user is in interactive chat, **When** they enter `/address swiggy <badge|id>`, `/address zomato <badge|id>`, `/address <hint>`, `/address clear`, or `/address`, **Then** the session updates per-platform or shared address overrides accordingly, clears all overrides on `/address clear`, and displays the current selection and saved addresses on `/address`.
4. **Given** a comparison finishes with resolved addresses on both platforms (including an optional warning on one platform), **When** the terminal output renders, **Then** both platforms' resolved addresses and badges are shown clearly and any resolution warning is prominently displayed.

---

### Edge Cases

- **Badge hash collision on the same platform**: If two distinct addresses on the same platform produce the same `slug-<2-char-hash>` badge, both colliding addresses widen their hash suffix to 4 characters (`slug-<4-char-hash>`), remaining 100% deterministic from each address's native identifier and never dependent on list order.
- **No descriptive building or label token**: When an address has no extractable building/society name and only a generic or empty label (e.g., numeric-only or stop-word-only text), its badge falls back deterministically to `<platform-prefix>-<4-char-hash>` (`sw-...` for Swiggy Food, `zm-...` for Zomato).
- **Order-independent stability**: If a platform reorders its returned saved address list between calls, every address keeps the exact same badge and native identifier, and any persisted user selection continues to match the same physical address.
- **Re-running after changing address in the Web UI**: Changing either platform's selected address or switching to/from a custom hint for the same food query triggers a fresh comparison rather than being treated as an identical in-flight or cached run.
- **Invalid or obsolete browser storage**: If the browser contains missing, corrupted, or incompatible address-selection state, the web app resets cleanly to platform defaults (`null` for both platforms and hint) without crashing or running legacy migration shims.
- **Platform fault isolation**: If one platform fails authentication, times out, or has a stale explicit address ID, the sibling platform's resolution and quote still complete and surface cleanly.
- **Explicit badge passed to per-platform CLI flag**: When a user passes a badge (e.g., `shantiniketan-4k`) to a platform-specific CLI flag, that platform matches it against its saved addresses' badges or native IDs without falling back silently if no match exists (treating an unrecognized explicit per-platform selector as a stale/invalid explicit selection).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST assign every saved delivery address a deterministic short `badge` computed solely from its platform, native address identifier, and building/locality (or non-generic label) — never from list index or ordering.
- **FR-002**: Badge generation MUST produce a lowercase `<slug>-<2-char-hash>` format using a visually unambiguous character set (excluding `i`, `l`, `o`, `u` from the hash), dropping generic building/road suffix words when descriptive words remain, and falling back to `<sw|zm>-<4-char-hash>` when no descriptive word is available.
- **FR-003**: If two saved addresses on the same platform collide on their 2-character badge suffix, the system MUST deterministically widen the colliding addresses' hash suffix to 4 characters without relying on list order.
- **FR-004**: System MUST ensure every saved address within a platform's returned list has a unique `display_name` by appending a distinguishing street/unit detail or the address's badge when two addresses would otherwise share the same display name.
- **FR-005**: System MUST preserve native platform address identifiers as the sole canonical identity for platform lookups and MUST NOT fabricate positional synthetic IDs to send to delivery lookup tools when a platform omits an address ID.
- **FR-006**: System MUST support independent per-platform address selection (Swiggy Food and Zomato separately) alongside an optional shared free-text address hint across the core comparison workflow, Web API, Web UI, and CLI.
- **FR-007**: Address resolution MUST follow this strict precedence order per platform: (1) explicit platform address selection, (2) explicit cross-platform custom/CLI hint, (3) in-query address hint, (4) platform default.
- **FR-008**: When an explicit platform address identifier is provided and no longer exists in that platform's saved addresses (or lacks a valid native identifier), the system MUST NOT silently fall back to the platform default; it MUST surface an explicit reselection prompt for that platform.
- **FR-009**: When a free-text address hint is provided, resolution MUST evaluate matching tiers in deterministic order: (1) exact badge or exact native ID, (2) exact display name or exact building/society, (3) substring building/society, (4) exact label, (5) substring label, display name, or full address.
- **FR-010**: When a free-text address hint matches two or more saved addresses at the winning tier, the system MUST return structured ambiguous candidates (with badge, display name, formatted address, and native identifier) and a clarification prompt listing the matching choices.
- **FR-011**: When a free-text address hint matches zero saved addresses on a platform and falls back to that platform's default address, the system MUST record and surface the fallback warning on that platform's resolved address metadata.
- **FR-012**: Comparison results MUST report structured per-platform resolved address metadata (platform, native identifier, badge, label, display name, formatted address, whether platform default was used, and any warning) and structured per-platform ambiguous candidates — replacing legacy single-string address fields cleanly with no backward-compatibility shims.
- **FR-013**: The Web UI address sheet MUST present independent radio-style saved-address groups for Swiggy Food and Zomato (each with a "Platform default" option and per-address cards showing badge, title, and full address), highlight active selections strictly by native address identifier, allow configuring both platforms before closing the sheet, and retain the custom address selector box below the saved-address groups.
- **FR-014**: The Web UI MUST keep selection modes mutually clear: selecting a saved address or "Platform default" clears any active custom hint; submitting a custom hint clears explicit per-platform selections so the custom hint takes effect immediately on both platforms.
- **FR-015**: The Web UI header and comparison results bar MUST accurately reflect per-platform selections and resolved addresses (showing "Platform default" for unselected platforms, displaying both platforms' resolved addresses and badges after a comparison, and visibly surfacing any platform fallback warning).
- **FR-016**: The Web UI MUST render clickable address cards inside the clarification view whenever structured ambiguous address candidates are returned, allowing the user to select an exact native address identifier and immediately re-run the comparison.
- **FR-017**: The Web UI MUST remove the cross-platform label-copying "Align both" action and suppress false mismatch banners when explicit addresses are selected on both platforms.
- **FR-018**: The CLI MUST display the `Badge` column in the saved-addresses table, support per-platform address options (`--swiggy-address`, `--zomato-address`) alongside `--address` in one-shot comparisons, support `/address swiggy <badge|id>`, `/address zomato <badge|id>`, `/address clear`, `/address <hint>`, and `/address` in interactive chat, and render both platforms' resolved addresses, badges, and warnings.
- **FR-019**: All functionality MUST remain strictly Phase 1 read-only (no order placement, checkout submission, payment initiation, or saved-address mutation).

### Key Entities *(include if feature involves data)*

- **Delivery Location**: A saved delivery address belonging to one platform, identified by its native platform address ID, enriched with a deterministic short `badge`, a platform-unique `display_name`, label, optional extracted building/society name, full formatted address, default flag, and native-ID validity flag.
- **Resolved Address**: The structured outcome of address resolution for a single platform during a comparison, capturing the platform, native address ID, badge, label, display name, formatted address, whether platform default was used, and an optional warning (such as a hint-not-found fallback notice).
- **Address Selection**: The user's desired delivery address configuration for a comparison, consisting of optional independent Swiggy Food and Zomato explicit selectors and an optional shared free-text address hint.
- **Ambiguous Address Candidates**: A per-platform list of matching Delivery Locations surfaced when a free-text address hint matches multiple saved addresses, enabling exact interactive disambiguation.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of saved addresses with duplicate labels on the same platform produce distinct deterministic badges and distinct display names, remaining invariant across arbitrary reorderings of the platform's address list.
- **SC-002**: Selecting a single saved address in the Web UI highlights exactly 1 card (0 false sibling highlights) and sends that exact native identifier only to the chosen platform.
- **SC-003**: 0% of stale or deleted explicit platform address selections silently fall back to a default address; 100% surface an actionable reselection prompt for the affected platform.
- **SC-004**: 100% of hint-not-found fallbacks and ambiguous-hint encounters surface visible warnings or interactive candidate pickers in both the Web UI and CLI outputs.
- **SC-005**: Users can select different saved addresses for Swiggy Food and Zomato in a single visit to the address sheet (without reopening it) and resolve an ambiguous address prompt in a single click.
- **SC-006**: Every comparison result displays resolved address identity (with badge) for both platforms independently, eliminating single-platform hiding and false cross-platform label mismatch banners.

## Assumptions

- **Single-user clean break**: Because `bhookh` is a single-user local application, no backward-compatibility shims are needed for legacy request/result schemas, graph state keys, or browser storage keys.
- **Phase 1 read-only scope**: Cross-platform physical address pairing/geocoding, address creation/editing, and checkout/ordering remain out of scope for Phase 1.
- **Native IDs from platforms**: Live Swiggy Food and Zomato address listings normally provide native string/numeric identifiers; records lacking a native identifier are flagged/excluded from explicit ID lookup rather than assigned positional IDs.
- **Existing authentication & comparison pipeline**: Existing OAuth 2.1 login, read-only tool filtering, and price comparison workflows remain unchanged outside address identity, selection, propagation, and display.
