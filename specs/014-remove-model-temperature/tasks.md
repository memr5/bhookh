---

description: "Actionable, TDD-ordered task list for removing the hardcoded model temperature setting"
---

# Tasks: Remove Model Temperature Setting

**Input**: Design documents from `/specs/014-remove-model-temperature/`

**Prerequisites**: `plan.md` (required), `spec.md` (required for user stories), `research.md`, `quickstart.md`

**Tests**: Required per Constitution Principle V (Red–Green–Refactor TDD). Update/add offline deterministic tests and observe them failing before editing production code.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., `US1`, `US2`)
- Include exact file paths in descriptions

## Path Conventions

- Single Python package (`src/bhookh/`, `tests/`) at the worktree repository root.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm clean baseline in the isolated worktree before making TDD edits.

- [X] T001 Verify baseline tests pass before changes via `uv run pytest` on `tests/unit/test_config.py` and `tests/integration/test_comparator_graph.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented.

*No foundational tasks required*: `build_default_model()` in `src/bhookh/agent/nodes.py` and `BhookhSettings` in `src/bhookh/config/settings.py` already exist, and no new models, settings, or dependencies are needed.

**Checkpoint**: Foundation ready — user story implementation can begin immediately.

---

## Phase 3: User Story 1 - Warning-Free Price Comparisons with Default Model Configuration (Priority: P1) 🎯 MVP

**Goal**: Omit the `temperature` parameter from `init_chat_model()` calls for the default configured model across both explicit provider credentials and ambient environment credentials (FR-001, FR-002, FR-003, FR-004, FR-005).

**Independent Test**: Run `uv run pytest tests/unit/test_config.py tests/integration/test_comparator_graph.py -k "build_default_model"` and confirm `init_chat_model` receives `api_key` when configured, receives no keyword arguments when relying on ambient credentials, and never receives `temperature`.

### Tests for User Story 1 (TDD — Write First, Observe Red) ⚠️

> **NOTE: Update these tests FIRST and verify they FAIL before editing `src/bhookh/agent/nodes.py`.**

- [X] T002 [P] [US1] Update `test_build_default_model_passes_provider_api_key` to assert `captured["kwargs"] == {"api_key": "from-settings-key"}` and `captured["kwargs"] == {}` (no `temperature` key) in `tests/unit/test_config.py`
- [X] T003 [P] [US1] Rename `test_build_default_model_passes_temperature_zero` to `test_build_default_model_omits_temperature` and assert `init_chat_model` is called without `temperature` for both explicit API key and ambient credential settings in `tests/integration/test_comparator_graph.py`
- [X] T004 [US1] Run targeted pytest (`uv run pytest tests/unit/test_config.py tests/integration/test_comparator_graph.py -k "build_default_model"`) to confirm Red failures before production edit

### Implementation for User Story 1 (Green)

- [X] T005 [US1] Remove `temperature=0` from both `init_chat_model(...)` calls in `build_default_model()` in `src/bhookh/agent/nodes.py`
- [X] T006 [US1] Re-run targeted pytest (`uv run pytest tests/unit/test_config.py tests/integration/test_comparator_graph.py -k "build_default_model"`) to verify US1 passes (Green)

**Checkpoint**: User Story 1 (MVP) is complete and independently verified.

---

## Phase 4: User Story 2 - Compatible Custom Model Selection (Priority: P2)

**Goal**: Verify that explicit `model_name` overrides passed to `build_default_model()` omit `temperature` while preserving provider-specific credential resolution (FR-002, FR-003, FR-004).

**Independent Test**: Run `uv run pytest tests/integration/test_comparator_graph.py -k "build_default_model"` and confirm explicit `model_name` overrides pass the overridden model identifier and matching provider `api_key` (or omit `api_key` when unset) with no `temperature` argument.

### Tests & Verification for User Story 2

- [X] T007 [US2] Add explicit `model_name` override test cases (with matching provider API key and with ambient credentials, asserting `temperature` is absent) to `tests/integration/test_comparator_graph.py`
- [X] T008 [US2] Run targeted pytest (`uv run pytest tests/integration/test_comparator_graph.py -k "build_default_model"`) to verify US2 custom model override behavior passes

**Checkpoint**: Both User Story 1 and User Story 2 are complete and independently verified.

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Repository-wide hygiene and mandatory quality gate verification.

- [X] T009 Confirm zero residual `temperature` parameter references remain in `src/` via `grep -rn "temperature" src/`
- [X] T010 Run all five mandatory quality gates (`uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`) per `specs/014-remove-model-temperature/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — run first to establish baseline.
- **Phase 2 (Foundational)**: Empty (no blocking setup needed).
- **Phase 3 (US1 — P1 MVP)**: Starts after Phase 1. `T002` and `T003` run before `T004` (Red); `T005` (Green) depends on `T004`; `T006` verifies `T005`.
- **Phase 4 (US2 — P2)**: Depends on `T005` (`build_default_model` fix) and `T003` (same file `tests/integration/test_comparator_graph.py`). `T008` depends on `T007`.
- **Phase 5 (Polish)**: Depends on Phases 3 and 4 completion.

### Parallel Opportunities

- `T002` (`tests/unit/test_config.py`) and `T003` (`tests/integration/test_comparator_graph.py`) touch different files and can be edited in parallel.

### Parallel Example: User Story 1

```bash
# Edit both test files in parallel (Red phase):
Task T002: Update tests/unit/test_config.py
Task T003: Update tests/integration/test_comparator_graph.py
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (T001) to confirm baseline.
2. Complete Phase 3 (T002–T006) following strict Red–Green TDD.
3. **STOP and VALIDATE**: Default model initialization omits `temperature` for both explicit and ambient credentials.

### Incremental Delivery

1. Deliver US1 (T002–T006) — fixes the single shared `build_default_model()` factory.
2. Deliver US2 (T007–T008) — locks in explicit `model_name` override coverage.
3. Complete Phase 5 (T009–T010) — verify zero residual `temperature` references and pass all five quality gates.

---

## Notes

- Operate strictly inside the feature worktree (`014-remove-model-temperature`).
- Keep tests strictly offline-safe and isolated from developer `.env` and `~/.config/bhookh/tokens.json` (Constitution Principle V & `.agents/review-learnings.md` #4).
- Do NOT introduce any new temperature config flag, environment variable, or CLI option (FR-005 & Constitution Principle I).
