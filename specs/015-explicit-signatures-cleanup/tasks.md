# Tasks: Explicit Signatures & Fail-Fast Contract Cleanup

**Input**: Design documents from `/specs/015-explicit-signatures-cleanup/`

**Prerequisites**: [plan.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/plan.md), [spec.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/spec.md), [research.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/research.md), [data-model.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/data-model.md), [internal-signatures.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/contracts/internal-signatures.md), [quickstart.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/quickstart.md)

**Tests**: Required by Constitution v1.1.0 Principle V (strict TDD: update/write failing tests before production edits in each story phase).

**Organization**: Tasks are grouped by user story in priority order so each phase produces an independently verifiable increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Maps task to its user story (`US1`, `US2`, `US3`, `US4`)
- Exact file paths are included in every task description

---

## Phase 1: Setup (Baseline Verification)

**Purpose**: Establish a clean pre-refactor baseline before altering signatures.

- [X] T001 Run baseline checks (`uv run pytest`, `uv run ruff check src tests`, `uv run ty check`, `uv run pydoclint src`) from repository root to confirm green starting state
- [X] T002 Snapshot current CLI help contracts (`uv run bhookh --help`, `uv run bhookh auth login --help`, `uv run bhookh compare --help`, `uv run bhookh serve --help`) for comparison in Phase 6

---

## Phase 2: Foundational (No Blocking New Infrastructure)

**Purpose**: This refactor adds no new packages, schemas, or shared infrastructure. Proceed directly to User Story 1 after Phase 1.

**Checkpoint**: Baseline verified — user story phases can begin.

---

## Phase 3: User Story 1 - Required Dependencies Passed Explicitly Inward (Priority: P1) 🎯 MVP

**Goal**: Convert caller-owned dependencies and required internal parameters from `= None` + lazy `or get_default()` fallbacks to required parameters resolved once at entrypoints.

**Independent Test**: Invoke `provider_api_key`, `get_platform_endpoint_config`, `FileTokenStorage`, `render_*`, `TokenReductionMiddleware`, `SessionStatusCache`, and `_parse_page_result` without required dependencies and confirm immediate `TypeError`; confirm all unit and contract tests for these modules pass with explicit arguments.

### Tests for User Story 1 (TDD — update/add failing assertions FIRST)

- [X] T003 [P] [US1] Update `provider_api_key` call in `tests/unit/test_config.py` to pass `model_name` explicitly and assert omitting it raises `TypeError`
- [X] T004 [P] [US1] Update `tests/unit/test_agent_middleware.py` to pass `cart_snapshot` explicitly to `TokenReductionMiddleware` and assert omitting it raises `TypeError`
- [X] T005 [P] [US1] Verify `tests/contract/test_auth_cli.py` and `tests/contract/test_compare_cli.py` pass `console` explicitly to `render_oauth_link` / `render_comparison_result` and assert missing `console` raises `TypeError`
- [X] T006 [P] [US1] Add explicit required-parameter assertions for `SessionStatusCache` in `tests/unit/test_web_cache.py` and `FileTokenStorage` in `tests/unit/test_token_storage.py` (confirm omitting `auth_service` / `tokens_path` raises `TypeError`)

### Implementation for User Story 1

- [X] T007 [P] [US1] Remove default and `or self.model` fallback for `BhookhSettings.provider_api_key` (`model_name`) per `data-model.md` in `src/bhookh/config.py`
- [X] T008 [P] [US1] Require `settings: BhookhSettings` in `get_platform_endpoint_config` and remove `settings or get_settings()` fallback in `src/bhookh/auth/models.py`
- [X] T009 [P] [US1] Require `FileTokenStorage.tokens_path` per `data-model.md` (preserving optional `FileTokenStorage.redirect_uri_used` per `data-model.md`) and remove `get_settings()` import/fallback in `src/bhookh/auth/storage.py`
- [X] T010 [P] [US1] Require `console: Console` in `render_oauth_link`, `render_auth_reports`, `render_saved_addresses`, and `render_comparison_result`, require `title: str` in `render_auth_reports`, remove unused `title` from `render_saved_addresses`, and remove all `console or Console()` fallbacks in `src/bhookh/cli/render.py`
- [X] T011 [P] [US1] Require `index_offset: int` in `_parse_page_result` and pass `index_offset=0` explicitly at the internal caller in `src/bhookh/mcp/addresses.py`
- [X] T012 [P] [US1] Require `TokenReductionMiddleware.cart_snapshot` per `data-model.md` in `src/bhookh/agent/middleware.py`
- [X] T013 [P] [US1] Require `SessionStatusCache.auth_service` per `data-model.md` (removing `auth_service or AuthService()`) and tighten `StatusProvider.status` (`platforms`, `offline`) per `data-model.md` in `src/bhookh/web/cache.py`
- [X] T014 [US1] Update `render_auth_reports` call sites to pass `title` explicitly in `src/bhookh/cli/auth_cmd.py` and `src/bhookh/cli/compare_cmd.py` (depends on T010)
- [X] T015 [US1] Run `uv run pytest tests/unit/test_config.py tests/unit/test_agent_middleware.py tests/unit/test_token_storage.py tests/unit/test_web_cache.py tests/contract/test_auth_cli.py tests/contract/test_compare_cli.py` and fix any issues until green

**Checkpoint**: User Story 1 complete — internal caller-owned dependencies for config, storage, endpoints, rendering, middleware, and status cache are required and explicit.

---

## Phase 4: User Story 2 - Remove Test-Only Hooks from Production Interfaces (Priority: P1)

**Goal**: Delete every test-only optional parameter/DI hook from production signatures (`overrides`, `path`, `prompt_fn`, `manual_prompt_fn`, `llm`, `query_parser`, `fetcher`, `swiggy_fetcher`, `zomato_fetcher`, `graph_builder`, `auth_service` on `create_web_app`) and migrate tests to boundary patching via `monkeypatch.setattr`.

**Independent Test**: Confirm none of the removed test-only parameters exist in `src/bhookh/` signatures and verify `tests/unit/test_mcp_overrides.py`, `tests/unit/test_callback_server.py`, `tests/unit/test_auth_service.py`, `tests/integration/test_comparator_graph.py`, `tests/unit/test_web_streaming.py`, `tests/contract/test_web_api.py`, and `tests/contract/test_serve_cli.py` all pass offline and isolated from `.env` / `tokens.json`.

### Tests for User Story 2 (TDD — migrate to boundary patching FIRST so they fail against old hooks/calls or assert clean signatures)

- [X] T016 [P] [US2] Refactor `tests/unit/test_mcp_overrides.py` to test `_read_overrides_file(path)` for custom/error files and call `load_tool_overrides()` with no arguments
- [X] T017 [P] [US2] Refactor `tests/unit/test_callback_server.py` to patch `builtins.input` instead of passing `prompt_fn` to `prompt_manual_callback`
- [X] T018 [P] [US2] Refactor `tests/unit/test_auth_service.py` to patch `builtins.input` (or `bhookh.auth.service.prompt_manual_callback`) instead of passing `manual_prompt_fn` to `AuthService`, and update `AuthService(settings=settings)` calls to match required `AuthService.settings` per `data-model.md`
- [X] T019 [P] [US2] Refactor `tests/integration/test_comparator_graph.py` to remove `query_parser=`, `swiggy_fetcher=`, `zomato_fetcher=`, pass required `model_name=` and `settings=`, and patch `bhookh.agent.nodes.build_default_model` and `bhookh.agent.nodes._run_live_platform_worker`
- [X] T020 [P] [US2] Refactor `tests/unit/test_web_streaming.py` to remove `graph_builder=`, pass required `model_name=` and `settings=`, and patch `bhookh.web.streaming.build_comparator_graph`
- [X] T021 [P] [US2] Refactor `tests/contract/test_web_api.py` to remove `auth_service=` and `graph_builder=`, pass required `settings=` and `model_name=` to `create_web_app`, and patch `bhookh.web.app.AuthService` and `bhookh.web.streaming.build_comparator_graph`
- [X] T022 [P] [US2] Update `tests/contract/test_serve_cli.py` fake `create_web_app` signature to accept required `settings` and `model_name`

### Implementation for User Story 2

- [X] T023 [P] [US2] Remove `path: Path | None = None` from `load_tool_overrides()` in `src/bhookh/mcp/overrides.py`
- [X] T024 [P] [US2] Remove `prompt_fn` from `prompt_manual_callback()` and call `input` directly in `src/bhookh/auth/callback.py`
- [X] T025 [US2] Require `AuthService.settings` and remove `AuthService.manual_prompt_fn` per `data-model.md` in `src/bhookh/auth/service.py`; call `prompt_manual_callback()` with no args (depends on T024)
- [X] T026 [US2] Remove `llm`, `query_parser`, `fetcher` from `create_parse_query_node` / `create_platform_node`, require `model_name: str` and `settings: BhookhSettings` in `build_default_model`, `create_parse_query_node`, `create_platform_node`, and `_run_live_platform_worker`, and remove `if query_parser is not None:` / `if fetcher is not None:` / `or get_settings()` branches in `src/bhookh/agent/nodes.py`
- [X] T027 [US2] Remove `llm`, `query_parser`, `swiggy_fetcher`, `zomato_fetcher` and require `model_name: str`, `settings: BhookhSettings` (and explicit `address_override: str | None`) in `build_comparator_graph` and `run_comparison` in `src/bhookh/agent/graph.py` (depends on T026)
- [X] T028 [US2] Remove `graph_builder` and require `model_name: str` and `settings: BhookhSettings` in `stream_comparison` in `src/bhookh/web/streaming.py` (depends on T027)
- [X] T029 [US2] Remove `auth_service` and `graph_builder` and require `settings: BhookhSettings` and `model_name: str` in `create_web_app` (constructing `AuthService(settings=settings)` and `SessionStatusCache(auth_service=...)` internally) in `src/bhookh/web/app.py` (depends on T013, T025, T028)
- [X] T030 [P] [US2] Resolve `settings = get_settings()` and `model_name = model or settings.model` in `serve_command` and pass explicitly to `create_web_app(settings=settings, model_name=model_name)` in `src/bhookh/cli/serve_cmd.py` (depends on T029)
- [X] T031 [P] [US2] Resolve `settings = get_settings()` and `model_name = model or settings.model` in `_execute_comparison` (making `address` and `model` required args without defaults) and pass explicitly to `run_comparison` in `src/bhookh/cli/compare_cmd.py` (depends on T027)
- [X] T032 [US2] Run `uv run pytest tests/unit/test_mcp_overrides.py tests/unit/test_callback_server.py tests/integration/test_comparator_graph.py tests/unit/test_web_streaming.py tests/contract/test_web_api.py tests/contract/test_serve_cli.py` and fix any issues until green

**Checkpoint**: User Story 2 complete — zero test-only optional hooks remain in agent, web, overrides, or manual-prompt production interfaces.

---

## Phase 5: User Story 3 - Remove Dead Flags, Unused Parameters, and Mode-Multiplexing Switches (Priority: P2)

**Goal**: Split `build_oauth_provider` into interactive and non-interactive builders, remove dead default-off flags and unused params (`apply_worker_overrides`, `overrides`, `swiggy_structured_content_interceptor`, `timeout_seconds`, `timeout`, `LoopbackCallbackServer.path`), require explicit args on `AuthService.login`/`status`/`_storage`, and delete all unreachable `snapshot is not None` guards.

**Independent Test**: Verify `build_oauth_provider` and `swiggy_structured_content_interceptor` no longer exist, verify `make_swiggy_interceptor(snapshot)` contains zero `snapshot is not None` checks, verify `load_filtered_platform_tools(platform, session, cart_snapshot)` applies overrides unconditionally, and confirm `tests/unit/test_mcp_client.py`, `tests/unit/test_auth_service.py`, and `tests/unit/test_callback_server.py` pass.

### Tests for User Story 3 (TDD — update/add failing assertions FIRST)

- [X] T033 [P] [US3] Update `tests/unit/test_mcp_client.py` to remove references to `swiggy_structured_content_interceptor`, `apply_worker_overrides=`, and `overrides=`; pass a `CartSnapshot()` directly to `make_swiggy_interceptor` and `load_filtered_platform_tools`, and patch `bhookh.mcp.client.load_tool_overrides` for custom override tests
- [X] T034 [P] [US3] Update `tests/unit/test_auth_service.py` to pass all required keyword-only arguments to `AuthService.login` and `AuthService.status` (`platforms`, `offline`) per `data-model.md`
- [X] T035 [P] [US3] Add assertion in `tests/unit/test_callback_server.py` verifying `LoopbackCallbackServer` preserves optional `LoopbackCallbackServer.port` and `LoopbackCallbackServer.wait_for_callback` (`timeout`) while removing `LoopbackCallbackServer.path` per `data-model.md`

### Implementation for User Story 3

- [X] T036 [P] [US3] Remove unused `LoopbackCallbackServer.path` parameter per `data-model.md` (use module constant `CALLBACK_PATH`) while preserving `LoopbackCallbackServer.port` and `LoopbackCallbackServer.wait_for_callback` defaults in `src/bhookh/auth/callback.py`
- [X] T037 [P] [US3] Replace `build_oauth_provider` with `build_interactive_oauth_provider` (requiring `callback_handler`, `on_auth_url`, `open_browser`) and `build_non_interactive_oauth_provider` (no browser/callback params) using module constant `_OAUTH_TIMEOUT_SECONDS = 300.0` in `src/bhookh/auth/provider.py`
- [X] T038 [US3] Update `src/bhookh/mcp/client.py`: require `snapshot: CartSnapshot` in `make_swiggy_interceptor` and delete all 6 `snapshot is not None` checks and `swiggy_structured_content_interceptor`; require `settings: BhookhSettings` and drop unused `timeout_seconds` in `open_platform_mcp_session` (calling `build_non_interactive_oauth_provider`); drop `apply_worker_overrides` and `overrides` from `load_filtered_platform_tools(platform, session, cart_snapshot)` so overrides always run via `load_tool_overrides()` (depends on T023, T037)
- [X] T039 [US3] Update `_run_live_platform_worker` in `src/bhookh/agent/nodes.py` to call `load_filtered_platform_tools(platform, session, cart_snapshot)` with the tightened 3-arg signature (depends on T038)
- [X] T040 [US3] Update `src/bhookh/auth/service.py`: require all args on `AuthService.login`, `AuthService.status` (`platforms`, `offline`), and `AuthService._storage` (`redirect_uri_used`) per `data-model.md`; drop `platforms or [Platform.SWIGGY, Platform.ZOMATO]`; call `build_interactive_oauth_provider` in `login` and `build_non_interactive_oauth_provider` in `_status_one` (depends on T037)
- [X] T041 [US3] Update composition roots `src/bhookh/cli/auth_cmd.py` and `src/bhookh/cli/compare_cmd.py` to resolve `get_settings()`, construct `AuthService(settings=settings)`, and pass explicit `platforms=[Platform.SWIGGY, Platform.ZOMATO]` / `targets` and `offline=` to `status(...)` (depends on T040)
- [X] T042 [US3] Run `uv run pytest tests/unit/test_mcp_client.py tests/unit/test_auth_service.py tests/unit/test_callback_server.py` and fix any issues until green

**Checkpoint**: User Story 3 complete — zero dead default-off flags, unused parameters, or mode-multiplexing OAuth flags remain.

---

## Phase 6: User Story 4 - Preserve Legitimate Optionality & End-User Contracts (Priority: P3)

**Goal**: Confirm end-user CLI commands, flags, help output, and documented domain optionality remain 100% intact.

**Independent Test**: Compare CLI help outputs against the T002 snapshot and run full contract test suite plus `resolve_delivery_location` / `fetch_saved_addresses` tests.

- [X] T043 [P] [US4] Run `uv run pytest tests/contract/ tests/unit/test_mcp_addresses.py` to verify all CLI, HTTP/SSE, and address-resolution contracts pass with zero regressions
- [X] T044 [P] [US4] Compare `uv run bhookh --help`, `uv run bhookh auth login --help`, `uv run bhookh compare --help`, and `uv run bhookh serve --help` against Phase 1 T002 snapshot to confirm zero CLI flag or default drift

**Checkpoint**: All 4 user stories independently verified.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Run final repository-wide quality gates, AST audit, and hygiene checks from `quickstart.md`.

- [X] T045 Run the AST optional-parameter audit from `specs/015-explicit-signatures-cleanup/quickstart.md` and confirm only documented boundary/domain defaults from `plan.md` Complexity Tracking remain across `src/bhookh/`
- [X] T046 Run full quality gates: `uv run pytest && uv run ruff check src tests && uv run ruff format --check src tests && uv run ty check && uv run pydoclint src` and resolve any warnings or formatting issues
- [X] T047 Review `git status` and `git diff --stat` to confirm only intended files changed (no leftover debug code, unused imports, or dead helpers) and remind user to remove the temporary Sync Impact Report HTML comment from `.specify/memory/constitution.md` before committing

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: No dependencies — run first.
- **Phase 3 (US1)**: Starts after Phase 1. Most tasks (`T003`–`T013`) touch distinct files and run in parallel.
- **Phase 4 (US2)**: Starts after Phase 3 (`T013` updates `SessionStatusCache` used by `T029`). Test updates (`T016`–`T022`) run in parallel; `T023`/`T024` run in parallel; `T025`→`T029`→`T030` and `T026`→`T027`→`T028`/`T031` follow import order.
- **Phase 5 (US3)**: Starts after Phase 4 (`src/bhookh/auth/service.py`, `src/bhookh/auth/callback.py`, `src/bhookh/agent/nodes.py`, `src/bhookh/cli/compare_cmd.py` are finalized in US2 before US3 updates them).
- **Phase 6 (US4)**: Starts after Phase 5.
- **Phase 7 (Polish)**: Starts after Phase 6.

### Parallel Opportunities
- **US1**: `T003`–`T006` in parallel, then `T007`–`T013` in parallel.
- **US2**: `T016`–`T022` in parallel, then `T023`, `T024`, `T026` in parallel.
- **US3**: `T033`–`T035` in parallel, then `T036` and `T037` in parallel.
- **US4**: `T043` and `T044` in parallel.

### Suggested MVP Scope
- **Phase 1 + Phase 3 (User Story 1)**: Eliminates all lazy `or get_default()` / `or Console()` / `or AuthService()` fallbacks in core utility, rendering, storage, middleware, and web-cache modules with immediate fail-fast safety.
- Complete Phases 4–7 in sequence for full Constitution v1.1.0 compliance.
