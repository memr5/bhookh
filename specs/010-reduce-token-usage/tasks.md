---

description: "Actionable, dependency-ordered task list for Reduce Token Usage (010-reduce-token-usage)"
---

# Tasks: Reduce Token Usage

**Input**: Design documents from `/specs/010-reduce-token-usage/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/tool-overrides-schema.md](./contracts/tool-overrides-schema.md), [contracts/middleware-and-interceptor.md](./contracts/middleware-and-interceptor.md), [quickstart.md](./quickstart.md)

**Tests**: Required per Constitution Principle V (strict Red–Green–Refactor TDD workflow). Write failing tests first within each user story before editing production code.

**Organization**: Tasks are grouped by user story (`US1` P1 MVP, `US2` P2, `US3` P2) so each slice can be built and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`) — omitted for Setup, Foundational, and Polish phases
- Every task includes exact repository-relative file paths

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm baseline repository health before modifying code.

- [ ] T001 Verify existing test suite and static checks pass before changes (`uv run pytest`, `uv run ruff check src tests`, `uv run ty check`, `uv run pydoclint src`) using `pyproject.toml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared internal state type referenced by both `mcp/client.py` (US3) and `agent/middleware.py` (US2) so stories can proceed cleanly.

- [X] T002 Create `CartSnapshot` model with fields per `data-model.md` (`CartSnapshot.last_cart_text`, `CartSnapshot.last_coupon_text`, `CartSnapshot.has_cart_url`) in `src/bhookh/mcp/client.py` and keep `src/bhookh/mcp/policy.py` untouched

**Checkpoint**: Foundation ready — US1, US2, and US3 implementation can proceed in priority order (or US1 & US2 in parallel on separate files).

---

## Phase 3: User Story 1 - Trim Redundant Tool Guidance and Unused Capabilities (Priority: P1) 🎯 MVP

**Goal**: Load worker-excluded tool names and concise description overrides from a standalone packaged JSON config (`src/bhookh/mcp/tool_overrides.json`), keeping live MCP `inputSchema`s untouched, falling back to live server descriptions for unknown tools, and leaving `src/bhookh/mcp/policy.py` and `src/bhookh/mcp/addresses.py` unchanged.

**Independent Test**: Run `uv run pytest tests/unit/test_mcp_overrides.py tests/unit/test_mcp_client.py` to confirm exclusions, description overrides, untouched live parameter schemas, unknown-tool fallback, stale-exclusion no-op, and fail-fast validation on malformed config.

### Tests for User Story 1 (TDD — write first, confirm FAIL)

- [X] T003 [P] [US1] Write unit tests covering `ToolOverridesConfig` loading, packaged default lookup, `extra="forbid"` rejection, blank key/value rejection, missing file error, and invalid JSON error in `tests/unit/test_mcp_overrides.py`
- [X] T004 [P] [US1] Add unit tests to `tests/unit/test_mcp_client.py` verifying `load_filtered_platform_tools(..., apply_worker_overrides=True)` excludes Swiggy/Zomato unused tools, replaces known descriptions without altering live `args_schema`, preserves live descriptions for unknown new allowed tools, ignores stale excluded names, keeps `apply_worker_overrides=False` backward compatible, and preserves `policy.py` allowlisting for `fetch_saved_addresses`

### Implementation for User Story 1

- [X] T005 [P] [US1] Create packaged JSON overrides data file matching `contracts/tool-overrides-schema.md` (with no `inputSchema` / `args_schema` entries) in `src/bhookh/mcp/tool_overrides.json`
- [X] T006 [P] [US1] Implement `PlatformToolOverrides`, `ToolOverridesConfig`, and cached `load_tool_overrides(path: Path | None = None)` enforcing `data-model.md` (`PlatformToolOverrides.excluded_tools`, `PlatformToolOverrides.descriptions`, `ToolOverridesConfig.swiggy`, `ToolOverridesConfig.zomato`) in `src/bhookh/mcp/overrides.py`
- [X] T007 [US1] Extend `load_filtered_platform_tools` with `apply_worker_overrides: bool = False`, `cart_snapshot: CartSnapshot | None = None`, and `overrides: ToolOverridesConfig | None = None` per `contracts/middleware-and-interceptor.md` (applying `overrides` after `filter_allowed_tools` and `_sanitize_tool`, leaving `args_schema` untouched) in `src/bhookh/mcp/client.py` (depends on T005, T006)
- [X] T008 [US1] Pass `apply_worker_overrides=True` from `_run_live_platform_worker` in `src/bhookh/agent/nodes.py` (depends on T007)

**Checkpoint**: User Story 1 is complete and independently verifiable — Swiggy/Zomato tool definitions drop below 14,000 / 8,500 chars while keeping 100% live parameter schemas and read-only policy intact.

---

## Phase 4: User Story 2 - Compact Conversation History and Scope Capabilities by Lookup Stage (Priority: P2)

**Goal**: Add `TokenReductionMiddleware` (`AgentMiddleware.awrap_model_call`) to compact superseded large lookup outputs without breaking `tool_call_id` pairing or stored LangGraph state, scope exposed tools per `LookupStage` (`[]` during `SYNTHESIZE`), keep menu context intact when a cart update fails, fall back safely if a stage matches zero live tools, and defer compaction for `CRAVING_DISCOVERY`.

**Independent Test**: Run `uv run pytest tests/unit/test_agent_middleware.py` verifying stage detection, tool scoping, empty-stage fallback, request-only compaction (original messages unmutated), retry preservation, failed-coupon collapse, valid `AIMessage`/`ToolMessage` pairing, and craving-discovery deferral.

### Tests for User Story 2 (TDD — write first, confirm FAIL)

- [X] T009 [P] [US2] Write unit tests for `LookupStage` transitions (Swiggy and Zomato), stage-scoped tool filtering, empty-stage fallback to full `request.tools`, `SYNTHESIZE` returning `tools=[]`, request-only `ToolMessage` compaction without mutating input messages, keeping `search_menu` uncompacted after a failed `update_food_cart`, collapsing failed `apply_food_coupon` after later success, preserving `tool_call_id` pairing, and deferring compaction for `QueryIntent.CRAVING_DISCOVERY` in `tests/unit/test_agent_middleware.py`

### Implementation for User Story 2

- [X] T010 [US2] Implement `LookupStage` (`data-model.md`: `LookupStage` trigger conditions and per-stage exposed tool sets), pure stage detector, request-only message compactor, and `TokenReductionMiddleware(AgentMiddleware)` implementing `awrap_model_call` with `request.override(messages=..., tools=...)` per `contracts/middleware-and-interceptor.md` in `src/bhookh/agent/middleware.py` (depends on T002, T009)
- [X] T011 [US2] Wire `TokenReductionMiddleware(platform=platform, intent=parsed_query.intent, cart_snapshot=cart_snapshot)` into `create_agent(..., middleware=[...])` inside `_run_live_platform_worker` in `src/bhookh/agent/nodes.py` (depends on T008, T010)

**Checkpoint**: User Stories 1 and 2 are independently functional — quadratic `search_menu`/`search_restaurants` replay and unnecessary per-stage tool schemas are eliminated while preserving upstream drift resilience and retry safety.

---

## Phase 5: User Story 3 - Eliminate Preventable Retries, Redundant Lookups, and Cross-Platform Prompt Bloat (Priority: P2)

**Goal**: Strip misleading Swiggy coupon UUID suffixes in the interceptor, preserve the last successful cart/coupon quote on late `get_food_cart` failure/HTTP 429, split static platform-specific prompts (moving dynamic address text out of system instructions), compact user JSON payloads, bind slim intent-specific structured output schemas, and pass `temperature=0` in `build_default_model()`.

**Independent Test**: Run `uv run pytest tests/unit/test_mcp_client.py tests/integration/test_comparator_graph.py` verifying coupon UUID stripping (plus no-op passthrough), late `get_food_cart` 429 `CartSnapshot` recovery, static platform-specific prompts, compact user payload JSON preserving `raw_query`, slim output schema conversion into `PlatformWorkerOutput`, and `temperature=0` model configuration.

### Tests for User Story 3 (TDD — write first, confirm FAIL)

- [X] T012 [P] [US3] Add unit tests in `tests/unit/test_mcp_client.py` for Swiggy `fetch_food_coupons` UUID stripping (and passthrough when absent), `CartSnapshot` tracking on `update_food_cart` / `apply_food_coupon` success (including resetting `last_coupon_text` on subsequent cart update), and returning captured non-error quote text when `get_food_cart` fails or raises HTTP 429
- [X] T013 [P] [US3] Add integration/unit tests in `tests/integration/test_comparator_graph.py` verifying static platform-specific system prompts (no address interpolation, no cross-platform rules), compact JSON user payload (`exclude_none=True, exclude_defaults=True`, `raw_query` preserved), `SinglePlatformQuoteOutput` and `CravingCandidatesOutput` conversion into `PlatformWorkerOutput`, and `temperature=0` passed to `init_chat_model`

### Implementation for User Story 3

- [X] T014 [US3] Add strict coupon UUID regex stripping for `fetch_food_coupons`, `CartSnapshot` recording on successful `update_food_cart` / `apply_food_coupon`, and non-fatal `CartSnapshot` fallback on failed/rate-limited `get_food_cart` inside `make_swiggy_interceptor` (keeping `swiggy_structured_content_interceptor` importable for compatibility) and wire it in `load_filtered_platform_tools` per `contracts/middleware-and-interceptor.md` in `src/bhookh/mcp/client.py` (depends on T002, T007, T012)
- [X] T015 [US3] Split static `_SWIGGY_SYSTEM_PROMPT` and `_ZOMATO_SYSTEM_PROMPT` (removing `{address_label}` interpolation and adding coupon-code/no-redundant-`get_food_cart` rules), add `build_compact_user_payload()`, add `SinglePlatformQuoteOutput` (`data-model.md`: `SinglePlatformQuoteOutput.quote`) and `CravingCandidatesOutput` (`data-model.md`: `CravingCandidatesOutput.candidates`) mapping back to `PlatformWorkerOutput`, pass fresh `CartSnapshot()` into `load_filtered_platform_tools` and `TokenReductionMiddleware`, and pass `temperature=0` in `build_default_model()` per `contracts/middleware-and-interceptor.md` in `src/bhookh/agent/nodes.py` (depends on T011, T013, T014)

**Checkpoint**: All three user stories are complete and independently verified offline.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Run full repository quality gates and validate real token reduction against the saved `"I want BMT from Subway"` baseline.

- [X] T016 Run full offline quality gates from `specs/010-reduce-token-usage/quickstart.md` (`uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`) and fix any issues
- [X] T017 Re-run the live `"I want BMT from Subway"` benchmark script referenced in `specs/010-reduce-token-usage/quickstart.md` and confirm SC-001 (≥60% token drop vs `121,248`), SC-002 (Swiggy `≤14,000` chars, Zomato `≤8,500` chars), SC-003 (first-attempt promo code success), and SC-004 (`≤9` LLM calls, valid Swiggy quote without lost HTTP 429 result)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies
- **Phase 2 (Foundational)**: Depends on Phase 1 — introduces `CartSnapshot` used by US2 and US3
- **Phase 3 (US1 — P1 MVP)**: Depends on Phase 2; delivers immediate tool-schema reduction independently
- **Phase 4 (US2 — P2)**: Middleware unit tests/module (`T009`, `T010`) depend only on Phase 2; wiring into `nodes.py` (`T011`) follows `T008`
- **Phase 5 (US3 — P2)**: Tests (`T012`, `T013`) can run in parallel; `T014` modifies `src/bhookh/mcp/client.py` after `T007`; `T015` modifies `src/bhookh/agent/nodes.py` after `T011` and `T014`
- **Phase 6 (Polish)**: Depends on all desired stories completing

### Parallel Opportunities

- Within **US1**: `T003`, `T004`, `T005`, and `T006` touch distinct files and can run in parallel before `T007`.
- Across **US1/US2**: `T009` and `T010` (`agent/middleware.py` + `tests/unit/test_agent_middleware.py`) touch distinct files from US1 (`mcp/overrides.py`, `mcp/tool_overrides.json`, `mcp/client.py`).
- Within **US3**: `T012` and `T013` touch distinct test files and can run in parallel.

---

## Parallel Example: User Story 1

```bash
# Write tests and standalone override config/loader in parallel:
T003: tests/unit/test_mcp_overrides.py
T004: tests/unit/test_mcp_client.py
T005: src/bhookh/mcp/tool_overrides.json
T006: src/bhookh/mcp/overrides.py
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. Complete Phase 1 (baseline check) + Phase 2 (`CartSnapshot`)
2. Complete Phase 3 (US1: `tool_overrides.json` + `overrides.py` + `load_filtered_platform_tools` integration)
3. Validate US1 independently (`uv run pytest tests/unit/test_mcp_overrides.py tests/unit/test_mcp_client.py`)

### Incremental Delivery

1. Add Phase 4 (US2: `TokenReductionMiddleware`) → verify compaction & stage scoping offline
2. Add Phase 5 (US3: UUID strip, `CartSnapshot` 429 fallback, static prompts, compact input, slim schemas, `temperature=0`) → verify offline
3. Execute Phase 6 (full quality gates + live `"I want BMT from Subway"` before/after benchmark)

---

## Notes

- All tasks preserve Constitution Principle III (`src/bhookh/mcp/policy.py` stays untouched as the sole deny-first safety gate) and Principle I (zero new dependencies).
- Commit after each completed phase or story slice if desired.
- Record actual before/after benchmark numbers after T017.
