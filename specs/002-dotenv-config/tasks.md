---

description: "Actionable, dependency-ordered task list for Dotenv Configuration Management"
---

# Tasks: Dotenv Configuration Management

**Input**: Design documents from `/specs/002-dotenv-config/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/env-contract.md`, `quickstart.md`

**Tests**: Unit and CLI contract tests are included to verify `.env` loading, 4-tier precedence, clean break from `BHOOKH_*`, and deterministic test isolation (SC-001 through SC-005).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Exact file paths are included in every task description

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Declare the runtime dependency and establish test isolation from developer-local `.env` files.

- [X] T001 Add `python-dotenv>=1.0.0` to `[project.dependencies]` in `pyproject.toml` and update `uv.lock` via `uv lock`
- [X] T002 [P] Create `tests/conftest.py` with an autouse fixture that stubs `bhookh.cli.app.load_env` by default (with opt-out marker for real dotenv tests) so pytest runs stay isolated from any local `.env`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Complete the clean break from legacy `BHOOKH_*` variable names across code and existing tests before wiring `.env` loading.

**⚠️ CRITICAL**: Must complete before User Story 1–3 implementation begins.

- [X] T003 Replace legacy `BHOOKH_*` reads with unprefixed names (`CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`) with no legacy fallback in `resolve_config_dir()` and `get_settings()` in `src/bhookh/config.py`, preserving canonical normalization and defaults in `data-model.md` for `BhookhSettings.config_dir`, `BhookhSettings.tokens_path`, `BhookhSettings.model`, `BhookhSettings.swiggy_mcp_url`, `BhookhSettings.zomato_mcp_url`, and `BhookhSettings.zomato_redirect_uri`
- [X] T004 [P] Update `--model` option help text from `BHOOKH_MODEL` to `MODEL` in `src/bhookh/cli/compare_cmd.py`
- [X] T005 [P] Update `BHOOKH_CONFIG_DIR` environment variable setup to `CONFIG_DIR` in `tests/contract/test_auth_cli.py`

**Checkpoint**: Unprefixed canonical variable names are active everywhere with no legacy `BHOOKH_*` references left in code or tests.

---

## Phase 3: User Story 1 - Automatic Loading of `.env` Settings on Every Command (Priority: P1) 🎯 MVP

**Goal**: Automatically discover and load `.env` at CLI startup so all project settings and external provider keys (`GOOGLE_API_KEY`, `XDG_CONFIG_HOME`) work without manual `export` commands.

**Independent Test**: Place `CONFIG_DIR`, `MODEL`, and `GOOGLE_API_KEY` in a `.env` file in a clean shell, invoke `bhookh auth status --offline --json` (and unit tests for `load_env()`), and verify values load cleanly while missing or empty values fall back to defaults.

### Implementation for User Story 1

- [X] T006 [US1] Implement `load_env(dotenv_path: Path | None = None) -> Path | None` in `src/bhookh/config.py` using `find_dotenv(usecwd=True)` and `load_dotenv(..., override=False)` per `contracts/env-contract.md`, returning `None` silently when missing and emitting a sanitized `stderr` warning on `OSError` without leaking secret values (including `GOOGLE_API_KEY` from `data-model.md` `.env`)
- [X] T007 [US1] Add a root `@app.callback()` in `src/bhookh/cli/app.py` that calls `load_env()` once at CLI startup before any subcommand (`auth`, `addresses`, `compare`, `chat`) executes

### Tests for User Story 1

- [X] T008 [P] [US1] Create `tests/unit/test_config.py` with unit tests for `load_env()`, `resolve_config_dir()`, and `get_settings()` covering CWD and ancestor `.env` discovery, empty/whitespace fallback for all `BhookhSettings` fields in `data-model.md`, `~` expansion for `CONFIG_DIR` and `XDG_CONFIG_HOME`, missing `.env` no-op, unreadable `.env` sanitized warning, `GOOGLE_API_KEY` loading into `os.environ`, and clean-break ignoring of legacy `BHOOKH_*` variables
- [X] T009 [P] [US1] Add a CLI contract test in `tests/contract/test_auth_cli.py` verifying that invoking `bhookh auth status --offline --json` with a `.env` file automatically loads `CONFIG_DIR` via the root callback

**Checkpoint**: User Story 1 is independently functional and tested — MVP complete.

---

## Phase 4: User Story 2 - Predictable Precedence Across CLI Flags, Shell Environment, `.env`, and Defaults (Priority: P1)

**Goal**: Guarantee strict 4-tier precedence (`CLI flags > shell env > .env > built-in defaults`) so one-off overrides work without editing `.env`.

**Independent Test**: Set `MODEL` and `CONFIG_DIR` in `.env`, override via shell env and via `--model` CLI flag, and verify higher-precedence values win in every case.

### Tests & Verification for User Story 2

- [X] T010 [P] [US2] Add precedence unit tests in `tests/unit/test_config.py` verifying shell environment variables override `.env` values (`override=False`) across `CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, `GOOGLE_API_KEY`, and `XDG_CONFIG_HOME`
- [X] T011 [P] [US2] Add a CLI contract test in `tests/contract/test_compare_cli.py` verifying `--model` overrides `MODEL` from both shell environment and `.env`

**Checkpoint**: User Story 2 precedence guarantees are verified across all 4 layers.

---

## Phase 5: User Story 3 - Ready-to-Use `.env.example` Template and Safe Secret Hygiene (Priority: P2)

**Goal**: Provide a tracked `.env.example` template and updated `README.md` so users can configure `bhookh` in seconds while keeping `.env` untracked.

**Independent Test**: Copy `.env.example` to `.env`, confirm all 7 variables from `data-model.md` are documented with safe defaults/placeholders, and confirm `.env` is ignored by Git while `.env.example` is tracked.

### Implementation for User Story 3

- [X] T012 [P] [US3] Create `.env.example` at repository root listing all 7 variables from `data-model.md` (`GOOGLE_API_KEY`, `MODEL`, `CONFIG_DIR`, `XDG_CONFIG_HOME`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`) with defaults/placeholders and concise inline comments
- [X] T013 [P] [US3] Update `README.md` to document copying `.env.example` to `.env` and update the Environment Variables table to the unprefixed canonical names
- [X] T014 [US3] Verify `.gitignore` excludes `.env` while allowing `.env.example` to be tracked (`git check-ignore .env .env.example`)

**Checkpoint**: All user stories (US1, US2, US3) are independently complete and documented.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Run full verification suite and quickstart scenarios to confirm zero regressions and 100% quality gate compliance.

- [X] T015 Run quality gates (`uv run pytest`, `uv run ruff check src tests`, `uv run ty check`, `uv run pydoclint src`) and execute the end-to-end validation scenarios in `specs/002-dotenv-config/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately (`T001`, `T002` in parallel).
- **Phase 2 (Foundational)**: Depends on Phase 1 (`T003`, `T004`, `T005` in parallel).
- **Phase 3 (US1 - P1 MVP)**: Depends on `T003` (`T006` → `T007`; `T008` and `T009` in parallel once `T006`/`T007` are done).
- **Phase 4 (US2 - P1)**: Depends on `T006` and `T007` (`T010`, `T011` in parallel).
- **Phase 5 (US3 - P2)**: Independent of Phase 3/4 code changes (`T012`, `T013` in parallel, then `T014`).
- **Phase 6 (Polish)**: Depends on all prior phases (`T015`).

### Parallel Opportunities

- Phase 1: `T001` (`pyproject.toml`) and `T002` (`tests/conftest.py`)
- Phase 2: `T003` (`src/bhookh/config.py`), `T004` (`src/bhookh/cli/compare_cmd.py`), and `T005` (`tests/contract/test_auth_cli.py`)
- Phase 3 tests: `T008` (`tests/unit/test_config.py`) and `T009` (`tests/contract/test_auth_cli.py`)
- Phase 4: `T010` (`tests/unit/test_config.py`) and `T011` (`tests/contract/test_compare_cli.py`)
- Phase 5: `T012` (`.env.example`) and `T013` (`README.md`)

## Implementation Strategy

### MVP First (User Story 1)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational clean break from `BHOOKH_*`).
2. Complete Phase 3 (US1: `load_env()` + `@app.callback()` + tests).
3. Validate US1 independently.

### Incremental Delivery

1. Add Phase 4 (US2: precedence verification tests).
2. Add Phase 5 (US3: `.env.example`, `README.md`, `.gitignore` verification).
3. Finish with Phase 6 (full quality gates + quickstart validation).
