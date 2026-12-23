---
description: "Dependency-ordered TDD task breakdown for feature 014-address-identity"
---

# Tasks: Address Identity & Per-Platform Selection

**Input**: Design documents from `specs/014-address-identity/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/web-api.md`, `contracts/cli-and-ui.md`, `quickstart.md`

**Tests**: MANDATORY per Constitution Principle V (Red–Green–Refactor TDD). Write failing tests first in each phase before implementing production code.

**Parallel Worker File Ownership** (zero overlapping files after Phase 2/US1 lands):
- **Worker A (Core, MCP & Agent)**: `src/bhookh/auth/models.py`, `src/bhookh/models/comparison.py`, `src/bhookh/mcp/addresses.py`, `src/bhookh/agent/{state,nodes,graph}.py`, `tests/unit/test_mcp_addresses.py`, `tests/unit/test_comparison_models.py`, `tests/integration/test_comparator_graph.py`
- **Worker B (Web API & CLI)**: `src/bhookh/web/{models,streaming}.py`, `src/bhookh/cli/{auth_cmd,compare_cmd,render}.py`, `tests/unit/test_web_models.py`, `tests/unit/test_web_streaming.py`, `tests/contract/test_web_api.py`, `tests/contract/test_auth_cli.py`, `tests/contract/test_compare_cli.py`
- **Worker C (Web PWA UI)**: `src/bhookh/web/static/{index.html,app.js,styles.css}`, `tests/contract/test_web_ui.py`

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story mapping (`[US1]`, `[US2]`, `[US3]`)
- Exact file paths included in every task

---

## Phase 1: Setup

**Purpose**: Confirm worktree isolation and baseline test health before starting TDD slices.

- [x] T001 Verify clean worktree baseline by running `uv run pytest` inside `/home/meet.ranoliya/workspace/.bhookh/tmp/address-identity`

---

## Phase 2: Foundational & User Story 1 — Unique Address Identity & Reliable Resolution (Priority: P1) 🎯 MVP

**Owner**: Worker A (Core, MCP & Agent)
**Goal**: Deterministic Option C badges, platform-unique `display_name`, native-ID enforcement (`has_native_id`), non-silent `resolve_delivery_location`, structured `ResolvedAddress` & `ComparisonResult` (clean break), and per-platform LangGraph state/node propagation.
**Independent Test**: `uv run pytest tests/unit/test_mcp_addresses.py tests/unit/test_comparison_models.py tests/integration/test_comparator_graph.py`

### Tests for User Story 1 (Write First — Must Fail Before Implementation) ⚠️

- [x] T002 [P] [US1] Add unit tests for `compute_address_badge` (slug extraction, generic suffix stripping, Crockford Base32 alphabet without `i/l/o/u`, fallback `sw-`/`zm-` 4-char hash, order independence, same-platform collision widening to 4-char hash), platform-unique `display_name` disambiguation, `has_native_id=False` handling without positional `swiggy-0` IDs, and `resolve_delivery_location` (explicit `address_id` exact ID & badge match, stale explicit ID fail-fast with `stale_address_id=True`, badge tier-1 hint match, ambiguous candidates with badges, hint-not-found fallback warning) in `tests/unit/test_mcp_addresses.py`
- [x] T003 [P] [US1] Add unit tests for `ResolvedAddress` validation and `ComparisonResult` clean break (`resolved_addresses: dict[Platform, ResolvedAddress]`, `ambiguous_addresses: dict[Platform, list[DeliveryLocation]]`, removal of `resolved_address_label`) in `tests/unit/test_comparison_models.py`
- [x] T004 [P] [US1] Add integration tests for `build_comparator_graph` and `run_comparison` covering independent `swiggy_address_id` / `zomato_address_id`, strict precedence (`explicit ID > address_hint_override > parsed_query.address_hint > platform default`), partial selection defaulting the unselected platform, stale explicit ID surfacing clarification without silent fallback, ambiguous hint populating `ComparisonResult.ambiguous_addresses`, and hint-fallback warning preserved on `ResolvedAddress.warning` in `tests/integration/test_comparator_graph.py`

### Implementation for User Story 1

- [x] T005 [P] [US1] Implement `compute_address_badge` and add `DeliveryLocation.badge` and `DeliveryLocation.has_native_id` (alongside existing `DeliveryLocation.platform`, `DeliveryLocation.address_id`, `DeliveryLocation.label`, `DeliveryLocation.formatted_address`, `DeliveryLocation.building_or_society`, `DeliveryLocation.display_name`, `DeliveryLocation.is_default` per `data-model.md`) in `src/bhookh/auth/models.py`
- [x] T006 [P] [US1] Add `ResolvedAddress` (`ResolvedAddress.platform`, `ResolvedAddress.address_id`, `ResolvedAddress.badge`, `ResolvedAddress.label`, `ResolvedAddress.display_name`, `ResolvedAddress.formatted_address`, `ResolvedAddress.used_default`, `ResolvedAddress.warning` per `data-model.md`) and update `ComparisonResult` (`ComparisonResult.resolved_addresses`, `ComparisonResult.ambiguous_addresses` per `data-model.md`, removing `resolved_address_label`) in `src/bhookh/models/comparison.py`
- [x] T007 [US1] Update `AddressSelectionResult` (`AddressSelectionResult.selected`, `AddressSelectionResult.ambiguous_candidates`, `AddressSelectionResult.used_default`, `AddressSelectionResult.stale_address_id`, `AddressSelectionResult.warning` per `data-model.md`), add list-level badge collision widening & unique `display_name` post-pass in `parse_locations_from_tool_result` / `fetch_saved_addresses`, flag missing native IDs with `has_native_id=False` (non-positional placeholder), and implement `resolve_delivery_location(locations, *, address_id=None, address_hint=None)` in `src/bhookh/mcp/addresses.py`
- [x] T008 [US1] Replace `ComparatorState` fields with clean-break per-platform keys (`ComparatorState.swiggy_address_id`, `ComparatorState.zomato_address_id`, `ComparatorState.address_hint_override`, `ComparatorState.swiggy_resolved_address`, `ComparatorState.zomato_resolved_address`, `ComparatorState.swiggy_ambiguous_addresses`, `ComparatorState.zomato_ambiguous_addresses`, `ComparatorState.swiggy_address_clarification`, `ComparatorState.zomato_address_clarification` per `data-model.md`) and delete `_merge_address_label` in `src/bhookh/agent/state.py`
- [x] T009 [US1] Update `PlatformWorkerOutput` (`PlatformWorkerOutput.resolved_address`, `PlatformWorkerOutput.ambiguous_addresses`, `PlatformWorkerOutput.address_clarification` per `data-model.md`), `PlatformFetcherFn`, `create_platform_node` precedence, `_run_live_platform_worker` (passing `address_id` and `address_hint`, propagating stale ID clarification, ambiguous candidates, and `ResolvedAddress.warning`), and `synthesize_node` in `src/bhookh/agent/nodes.py`
- [x] T010 [US1] Update `run_comparison` signature and initial graph state to accept `swiggy_address_id`, `zomato_address_id`, and `address_hint_override` (clean break removing `address_override`) in `src/bhookh/agent/graph.py`

**Checkpoint**: User Story 1 & Foundational Core/MCP/Agent slice is complete and passes `tests/unit/test_mcp_addresses.py`, `tests/unit/test_comparison_models.py`, and `tests/integration/test_comparator_graph.py`. Worker B and Worker C can now execute in parallel!

---

## Phase 3: User Story 2 — Independent Per-Platform Selection & Interactive Disambiguation in Web App (Priority: P2)

**Goal**: Clean-break Web API (`CompareRequest.addresses` + `CompareRequest.address_hint`) and redesigned Web PWA UI (`#address-sheet` per-platform radio groups with badges, mutually clear modes, v2 `localStorage`, two-platform header & results bar with warnings, one-click ambiguity picker, removal of broken "Align both" and false mismatch banners).
**Independent Test**:
- Web API: `uv run pytest tests/unit/test_web_models.py tests/unit/test_web_streaming.py tests/contract/test_web_api.py`
- Web PWA UI: `uv run pytest tests/contract/test_web_ui.py`

### Tests for User Story 2 (Write First — Must Fail Before Implementation) ⚠️

- [x] T011 [P] [US2] **(Worker B)** Update unit tests for `PlatformAddressSelection` (`swiggy`, `zomato` whitespace normalization) and `CompareRequest` (`addresses` + `address_hint`, clean break removing `address`) in `tests/unit/test_web_models.py`
- [x] T012 [P] [US2] **(Worker B)** Update unit tests for `stream_comparison` verifying `swiggy_address_id`, `zomato_address_id`, and `address_hint_override` forwarding into graph `initial_state` and SSE `result` serialization of `resolved_addresses` + `ambiguous_addresses` in `tests/unit/test_web_streaming.py`
- [x] T013 [P] [US2] **(Worker B)** Update contract tests for `POST /api/compare` (per-platform `addresses` + `address_hint`, structured `resolved_addresses` + `ambiguous_addresses`) and `GET /api/status` (`badge` and `has_native_id` on saved addresses) in `tests/contract/test_web_api.py`
- [x] T014 [P] [US2] **(Worker C)** Update Web UI contract tests verifying `bhookh.selected_addresses.v2`, per-platform radio groups in `#address-sheet`, strict `address_id` selection matching, removal of `#sheet-align-card` / "Align both", mutually clear custom selector mode, two-platform `#resolved-address-bar` with warnings, and clickable ambiguity candidate rendering in `#clarification-card` in `tests/contract/test_web_ui.py`

### Implementation for User Story 2

- [x] T015 [P] [US2] **(Worker B)** Add `PlatformAddressSelection` (`PlatformAddressSelection.swiggy`, `PlatformAddressSelection.zomato` per `data-model.md`) and update `CompareRequest` (`CompareRequest.query`, `CompareRequest.addresses`, `CompareRequest.address_hint`, `CompareRequest.prior_context`, `CompareRequest.filters` per `data-model.md`, removing legacy `address`) in `src/bhookh/web/models.py`
- [x] T016 [US2] **(Worker B)** Update `stream_comparison` to forward `swiggy_address_id=request.addresses.swiggy`, `zomato_address_id=request.addresses.zomato`, and `address_hint_override=request.address_hint` into `initial_state` in `src/bhookh/web/streaming.py`
- [x] T017 [P] [US2] **(Worker C)** Update `#address-sheet` markup (remove `#sheet-align-card`, add per-platform radio-group container & Done footer button, update `#custom-address-form` helper text mentioning badges) and add ambiguity candidate picker mount inside `#clarification-card` in `src/bhookh/web/static/index.html`
- [x] T018 [P] [US2] **(Worker C)** Add CSS styles for deterministic badge pills, per-platform saved-address radio groups, inline resolution warning callouts, and clickable ambiguity candidate cards in `src/bhookh/web/static/styles.css`
- [x] T019 [US2] **(Worker C)** Implement `bhookh.selected_addresses.v2` storage, strict `(platform, address_id)` active highlighting, stay-open per-platform radio selection + Done close, mutually clear custom hint submission, per-platform header lookup (`Swiggy: <badge> · Zomato: Default`), `runKey` inclusion of `state.addresses`, two-platform `#resolved-address-bar` with surfaced `ResolvedAddress.warning`, false-mismatch suppression, and clickable `#clarification-card` ambiguity recovery in `src/bhookh/web/static/app.js`

**Checkpoint**: User Story 2 (Web API + Web PWA UI) passes all unit and contract tests independently.

---

## Phase 4: User Story 3 — CLI Badge Visibility & Per-Platform Address Targeting (Priority: P3)

**Owner**: Worker B (can run in parallel with Worker C's UI tasks once Worker B finishes T015–T016!)
**Goal**: `Badge` column in `bhookh addresses`, `--swiggy-address` / `--zomato-address` flags in `bhookh compare`, `/address swiggy|zomato|clear` commands in `bhookh chat`, and two-platform `ResolvedAddress` + warning rendering in `render_comparison_result`.
**Independent Test**: `uv run pytest tests/contract/test_auth_cli.py tests/contract/test_compare_cli.py`

### Tests for User Story 3 (Write First — Must Fail Before Implementation) ⚠️

- [x] T020 [P] [US3] Update CLI contract tests for `bhookh addresses` verifying the `Badge` column in Rich table output and `badge` / `has_native_id` fields in `--json` output in `tests/contract/test_auth_cli.py`
- [x] T021 [P] [US3] Update CLI contract tests for `bhookh compare` (`--swiggy-address`, `--zomato-address`, `--address`, JSON output with `resolved_addresses` + `ambiguous_addresses`), `bhookh chat` (`/address swiggy <badge|id>`, `/address zomato <badge|id>`, `/address clear`, `/address <hint>`, `/address`), and `render_comparison_result` (both platforms' `ResolvedAddress` with badges and surfaced warnings) in `tests/contract/test_compare_cli.py`

### Implementation for User Story 3

- [x] T022 [P] [US3] Add `Badge` column and updated CLI tip to `render_saved_addresses`, and update `render_comparison_result` to render both platforms' `ResolvedAddress` (display name, badge, default tag, and prominent warning) in `src/bhookh/cli/render.py`
- [x] T023 [P] [US3] Verify `addresses_command` JSON serialization includes `badge` and `has_native_id` from `DeliveryLocation` in `src/bhookh/cli/auth_cmd.py`
- [x] T024 [US3] Add `--swiggy-address` and `--zomato-address` options to `compare_command` and `chat_command`, wire `_execute_comparison` to `run_comparison(..., swiggy_address_id=..., zomato_address_id=..., address_hint_override=...)`, and implement `/address swiggy <badge|id>`, `/address zomato <badge|id>`, `/address clear`, `/address <hint>`, and `/address` in `src/bhookh/cli/compare_cmd.py`

**Checkpoint**: User Story 3 (CLI) passes all contract tests independently.

---

## Phase 5: Polish, Quality Gates & Live Verification

**Purpose**: Cross-cutting verification, static quality gates, live PWA smoke test on assigned port `8001`, and pre-commit code review.

- [x] T025 Run all five mandatory quality gates inside `/home/meet.ranoliya/workspace/.bhookh/tmp/address-identity`: `uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, and `uv run pydoclint src`
- [x] T026 Verify live Web PWA behavior on `bhookh serve --port 8001` against the scenarios in `specs/014-address-identity/quickstart.md`
- [x] T027 Run the `code-reviewer` pre-commit review workflow, resolve any valid `P1_CRITICAL`/`P2_IMPORTANT` findings, and stamp the staged diff before committing on branch `address-identity`

---

## Dependencies & Execution Order

### Phase & Worker Dependencies

```text
Phase 1 (T001)
  └──► Phase 2 / US1 — Worker A: Core, MCP & Agent (T002–T010) [BLOCKS B & C]
         ├──► Phase 3 / US2 (API) + Phase 4 / US3 (CLI) — Worker B (T011–T013, T015–T016, T020–T024)
         └──► Phase 3 / US2 (PWA UI) — Worker C (T014, T017–T019)
                └──► Phase 5: Quality Gates & Review (T025–T027)
```

- **Phase 2 (US1 — Worker A)** MUST complete first so `DeliveryLocation.badge`, `ResolvedAddress`, `ComparisonResult`, and `run_comparison` signatures are stable.
- Once Phase 2 completes, **Worker B** (Web API + CLI) and **Worker C** (Web PWA UI) own completely disjoint files and can execute 100% in parallel.
- Within every phase, test tasks (`T002–T004`, `T011–T014`, `T020–T021`) MUST be written and observed failing before implementing production code.

### Parallel Execution Example (Post-US1)

```text
# After Worker A completes T002–T010:
Worker B: T011, T012, T013 -> T015, T016 -> T020, T021 -> T022, T023, T024
Worker C: T014 -> T017, T018 -> T019
```

## Implementation Strategy

1. **MVP First (US1)**: Deliver deterministic badges, native-ID safety, fail-fast stale ID handling, surfaced fallback warnings, and structured per-platform graph outputs.
2. **Parallel Interface Delivery (US2 + US3)**: Dispatch Worker B (Web API & CLI) and Worker C (Web PWA UI) simultaneously on disjoint files against the frozen contracts in `contracts/web-api.md` and `contracts/cli-and-ui.md`.
3. **Verification Gate**: Run all 5 static/test quality gates + live port `8001` verification + `code-reviewer` before committing on `address-identity`.
