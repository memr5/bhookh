# Tasks: Simplified Environment Settings Loading

**Input**: Design documents from `/specs/003-simplify-env-settings/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/config-interface.md`, `quickstart.md`

**Tests**: Existing unit and contract test suites for configuration (`tests/unit/test_config.py`, `tests/contract/test_auth_cli.py`, `tests/contract/test_compare_cli.py`) and test isolation (`tests/conftest.py`) are updated alongside implementation so all quality gates remain green.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., `US1`, `US2`, `US3`)
- Exact file paths are included in every task description

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Swap direct configuration dependency from `python-dotenv` to `pydantic-settings`

- [X] T001 Update direct dependencies in `pyproject.toml` to add `pydantic-settings>=2.10.0` and remove `python-dotenv>=1.0.0`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Ensure the local environment has the updated dependency metadata synced before implementation

- [X] T002 Sync environment dependencies and lockfile via `uv sync --extra dev` verifying `pydantic-settings` imports cleanly (updates `uv.lock`)

**Checkpoint**: Foundation ready — user story implementation can now begin.

---

## Phase 3: User Story 1 - Single-Step Settings Loading from `.env` and Environment (Priority: P1) 🎯 MVP

**Goal**: Load all application settings and provider credentials through one validated, frozen `BhookhSettings(BaseSettings)` model reading `.env` from the current working directory, and wire provider API keys into `build_default_model()`.

**Independent Test**: Place valid values for `CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, and `GOOGLE_API_KEY` in a `.env` file in the current working directory with none exported in the shell, call `get_settings()` and `build_default_model()`, and verify all settings and credentials resolve accurately.

### Implementation for User Story 1

- [X] T003 [US1] Implement `BhookhSettings(BaseSettings)` and `get_settings()` in `src/bhookh/config.py` with `SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", frozen=True)`, `@model_validator(mode="before")` whitespace/empty normalization and tilde/`XDG_CONFIG_HOME` resolution, and `provider_api_key()`, implementing every field and derived property per `data-model.md` (`BhookhSettings.config_dir`, `BhookhSettings.xdg_config_home`, `BhookhSettings.model`, `BhookhSettings.swiggy_mcp_url`, `BhookhSettings.zomato_mcp_url`, `BhookhSettings.zomato_redirect_uri`, `BhookhSettings.google_api_key`, `BhookhSettings.openai_api_key`, `BhookhSettings.anthropic_api_key`, `BhookhSettings.tokens_path`)
- [X] T004 [US1] Update `build_default_model()` in `src/bhookh/agent/nodes.py` to resolve `api_key = resolved.provider_api_key(chosen)` and pass `api_key=api_key` to `init_chat_model()` when set per `contracts/config-interface.md`
- [X] T005 [P] [US1] Update unit tests in `tests/unit/test_config.py` to cover CWD `.env` loading, built-in defaults, empty/whitespace fallback, tilde expansion, `XDG_CONFIG_HOME` resolution, `tokens_path` derivation, and `provider_api_key()` lookup

**Checkpoint**: User Story 1 is functional and independently testable.

---

## Phase 4: User Story 2 - Simple, Predictable `.env` Lookup Without Fallback Chains (Priority: P1)

**Goal**: Remove `load_env()`, `resolve_config_dir()`, parent-directory `.env` traversal, custom path overrides, unreadable-file fallback plumbing, and the Typer startup callback so `.env` lookup is strictly current working directory only.

**Independent Test**: Place a `.env` file in a parent directory while running from a child directory without a `.env` file, and confirm the parent `.env` is ignored and built-in defaults apply without errors or warnings.

### Implementation for User Story 2

- [X] T006 [US2] Remove `load_env()`, `resolve_config_dir()`, and unused `dotenv`/`os`/`sys` imports from `src/bhookh/config.py` per `contracts/config-interface.md`
- [X] T007 [P] [US2] Remove the `load_env` import and `@app.callback() def _startup()` hook from `src/bhookh/cli/app.py`
- [X] T008 [US2] Update unit tests in `tests/unit/test_config.py` to remove `load_env()` tests and verify that a parent directory's `.env` is ignored from a subdirectory and a missing `.env` in CWD succeeds silently

**Checkpoint**: User Stories 1 and 2 both work independently with zero separate `.env` startup loader.

---

## Phase 5: User Story 3 - Predictable Precedence and Safe Validation (Priority: P2)

**Goal**: Preserve CLI flag > shell environment > `.env` > defaults precedence, ignore unrecognized extra variables, prevent secret leakage via `SecretStr`, and maintain deterministic pytest isolation from developer `.env` files.

**Independent Test**: Override `.env` values via shell environment variables and `--model` CLI flag, verify `repr(settings)`/`str(settings)` mask API keys, and run the full test suite with a local `.env` present.

### Implementation for User Story 3

- [X] T009 [US3] Update `_isolate_from_local_dotenv` in `tests/conftest.py` to monkeypatch `BhookhSettings.model_config["env_file"] = None` (replacing the removed `bhookh.cli.app.load_env` stub) while preserving `@pytest.mark.use_real_dotenv`
- [X] T010 [P] [US3] Add/update unit tests in `tests/unit/test_config.py` verifying shell environment precedence over `.env`, ignored extra `.env` keys, and `SecretStr` masking in `repr()`/`str()`
- [X] T011 [P] [US3] Verify and update CLI contract tests in `tests/contract/test_auth_cli.py` and `tests/contract/test_compare_cli.py` to confirm CWD `.env` loading and `--model` > shell > `.env` precedence without `load_env()`

**Checkpoint**: All user stories (US1, US2, US3) are independently functional and verified.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Documentation alignment and final verification across all project quality gates

- [X] T012 [P] Update the Environment Variables (`.env`) section in `README.md` (and check `.env.example` comments) to document CWD-only `.env` loading without parent-directory traversal
- [X] T013 Run all validation scenarios from `specs/003-simplify-env-settings/quickstart.md` and full quality gates (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, `uv run pydoclint src/`)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — starts immediately (`T001`)
- **Foundational (Phase 2)**: Depends on Setup (`T001` → `T002`)
- **User Story 1 (Phase 3)**: Depends on Foundational (`T002` → `T003` → `T004`, `T005`)
- **User Story 2 (Phase 4)**: Depends on `T003` (`T006` and `T007` can run in parallel, followed by `T008`)
- **User Story 3 (Phase 5)**: Depends on `T003` and `T007` (`T009`, `T010`, `T011` can run in parallel once `BhookhSettings` and `app.py` are updated)
- **Polish (Phase 6)**: Depends on all user stories (`T012` in parallel with final review, then `T013`)

### Parallel Opportunities

- **Phase 3 (US1)**: `T004` (`src/bhookh/agent/nodes.py`) and `T005` (`tests/unit/test_config.py`) can run in parallel after `T003`.
- **Phase 4 (US2)**: `T006` (`src/bhookh/config.py`) and `T007` (`src/bhookh/cli/app.py`) can run in parallel.
- **Phase 5 (US3)**: `T009` (`tests/conftest.py`), `T010` (`tests/unit/test_config.py`), and `T011` (`tests/contract/test_auth_cli.py`, `tests/contract/test_compare_cli.py`) touch distinct files and can run in parallel.

---

## Implementation Strategy

### MVP First (User Story 1 + User Story 2)

1. Complete Phase 1–2 (`T001`–`T002`) to add `pydantic-settings` and remove `python-dotenv`.
2. Complete Phase 3 (`T003`–`T005`) for unified `BhookhSettings(BaseSettings)` + `build_default_model()` credential wiring.
3. Complete Phase 4 (`T006`–`T008`) to remove `load_env()`, `resolve_config_dir()`, and `app.py`'s startup callback.
4. Complete Phase 5 (`T009`–`T011`) for test isolation, precedence, and secret-safety verification.
5. Complete Phase 6 (`T012`–`T013`) for `README.md` updates and full quality gates.
