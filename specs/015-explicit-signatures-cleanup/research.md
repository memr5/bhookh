# Phase 0 Research: Explicit Signatures & Fail-Fast Contract Cleanup

All unknowns were resolved directly from the codebase audit and Constitution v1.1.0. No external web research is required.

## Decision 1: Composition Root Resolution vs. Internal Lazy Fallbacks
- **Decision**: Resolve `BhookhSettings` via `get_settings()`, `model_name` via `model or settings.model`, `Console()`, and `AuthService(settings=settings)` exclusively at top-level entrypoints (`cli/auth_cmd.py`, `cli/compare_cmd.py`, `cli/serve_cmd.py`, and `web/app.py:create_web_app` for constructing `AuthService`/`SessionStatusCache` from its required `settings` argument). All downstream functions declare those dependencies as required parameters.
- **Rationale**: Satisfies Principle II ("resolved once at the composition root and passed explicitly inward") and eliminates every `settings or get_settings()`, `console or Console()`, and `auth_service or AuthService()` fallback across `src/bhookh/`.
- **Alternatives considered**:
  - Keep `settings: BhookhSettings | None = None` on inner helpers: rejected—directly violates Constitution v1.1.0 Principle II.
  - Introduce a global settings singleton container: rejected—adds speculative abstraction (Principle I) and hides dependencies from signatures.

## Decision 2: Removing Test-Only Optional Parameters via Boundary Patching
- **Decision**: Delete all optional parameters that exist solely for test injection (`llm`, `query_parser`, `swiggy_fetcher`, `zomato_fetcher`, `fetcher`, `graph_builder`, `auth_service` on `create_web_app`, `overrides`, `path` on `load_tool_overrides`, `manual_prompt_fn` on `AuthService`, `prompt_fn` on `prompt_manual_callback`). Update tests to either pass fakes for already-required parameters (e.g., `SessionStatusCache(auth_service=fake)`, `render_*(..., console=console)`) or patch real module boundaries with `monkeypatch.setattr`:
  - `tests/integration/test_comparator_graph.py`: patch `bhookh.agent.nodes.build_default_model` (returning a fake structured-output model for `parse_query_node`) and `bhookh.agent.nodes._run_live_platform_worker` (returning `PlatformWorkerOutput`), passing required `settings=test_settings` and `model_name=test_settings.model` to `run_comparison`.
  - `tests/contract/test_web_api.py`: patch `bhookh.web.app.AuthService` and `bhookh.web.streaming.build_comparator_graph`, calling `create_web_app(settings=test_settings, model_name=test_settings.model)`.
  - `tests/unit/test_web_streaming.py`: patch `bhookh.web.streaming.build_comparator_graph`, calling `stream_comparison(request, model_name=..., settings=...)`.
  - `tests/unit/test_mcp_client.py`: patch `bhookh.mcp.client.load_tool_overrides` when supplying custom overrides; pass a `CartSnapshot()` instance directly.
  - `tests/unit/test_mcp_overrides.py`: test `_read_overrides_file(path)` directly for custom file/validation cases and patch `_DEFAULT_OVERRIDES_PATH` (with `_load_default_tool_overrides.cache_clear()`) if verifying default loading behavior.
  - `tests/unit/test_callback_server.py` & `tests/unit/test_auth_service.py`: patch `builtins.input` (or `bhookh.auth.service.prompt_manual_callback` in `test_auth_service.py`).
- **Rationale**: Satisfies Principle V ("Production signatures MUST NOT include test-only optional parameters") while preserving deterministic, offline-safe tests isolated from `.env` and local token stores.
- **Alternatives considered**:
  - Keep DI seams on `create_web_app` and `build_comparator_graph`: rejected—explicitly declined by user and disallowed by Constitution v1.1.0 Principle V.
  - Create separate `*_for_test` entrypoints in `src/`: rejected—still leaks test-only plumbing into production modules.

## Decision 3: Splitting Mode-Multiplexing OAuth Provider Builder
- **Decision**: Replace `build_oauth_provider(..., open_browser=True, callback_handler=None, on_auth_url=None, interactive=True, timeout=300.0)` with two branch-free functions using a module constant `_OAUTH_TIMEOUT_SECONDS = 300.0`:
  - `build_interactive_oauth_provider(platform, endpoint_config, storage, redirect_uri, *, callback_handler, on_auth_url, open_browser)`
  - `build_non_interactive_oauth_provider(platform, endpoint_config, storage, redirect_uri)`
- **Rationale**: Eliminates the `interactive` boolean flag, removes 4 `if`/ternary branches, drops unused `timeout`, and makes invalid states (e.g., `interactive=True` without `callback_handler`, or `interactive=False` with `open_browser=True`) unrepresentable in the type system (Principles I & II).
- **Alternatives considered**:
  - Keep one function with runtime `if interactive and callback_handler is None: raise ValueError(...)`: rejected—runtime check is weaker than two focused signatures and retains the mode boolean.

## Decision 4: Always-On Worker Overrides & Required `CartSnapshot`
- **Decision**:
  - Make `snapshot: CartSnapshot` required in `make_swiggy_interceptor(snapshot: CartSnapshot)` and delete module-level `swiggy_structured_content_interceptor`.
  - Remove `apply_worker_overrides=False` and `overrides=None` from `load_filtered_platform_tools(platform, session, cart_snapshot)`. Worker overrides always run via `load_tool_overrides()`.
  - Make `cart_snapshot` required in `TokenReductionMiddleware.__init__(self, platform, intent, cart_snapshot)`.
- **Rationale**: Production always creates `CartSnapshot()` and always passes `apply_worker_overrides=True`; removing the dead default-off branch removes 6 `snapshot is not None` guards and multiple conditional branches.
- **Alternatives considered**:
  - Leave `apply_worker_overrides=True` as a default flag: rejected—still a dead flag because zero callers ever pass `False` in production.

## Decision 5: Keeping `_execute_comparison` Wrapper with Required Args
- **Decision**: Keep `bhookh.cli.compare_cmd._execute_comparison(query: str, *, address: str | None, model: str | None)` (removing the `= None` defaults only, not deleting the function) so `tests/contract/test_compare_cli.py` continues to patch that clean CLI-to-workflow seam cleanly.
- **Rationale**: Minimizes unrelated churn in 6 contract tests while eliminating defaults inside `_execute_comparison` and resolving `settings = get_settings()` / `model_name = model or settings.model` inside `_execute_comparison` before calling `run_comparison`.
- **Alternatives considered**:
  - Inline `_execute_comparison`: adds extra mock churn across 6 contract tests without removing any real optionality or fallback.

## Decision 6: Handling `AuthService.login` and `AuthService._storage`
- **Decision**:
  - On `AuthService.login`, remove defaults from all 6 keyword-only arguments (`open_browser: bool`, `redirect_uri: str | None`, `manual: bool`, `port: int | None`, `skip_verify: bool`, `on_auth_url: AuthUrlCallback`), forcing callers to pass all values explicitly.
  - On `AuthService._storage`, require `redirect_uri_used: str | None` (pass `redirect_uri_used=None` explicitly at the 3 non-login internal call sites).
  - On `AuthService.status` and `StatusProvider.status`, require `platforms: list[Platform]` and `offline: bool` (removing `platforms or [Platform.SWIGGY, Platform.ZOMATO]`).
- **Rationale**: Explicit at every boundary without introducing an unnecessary single-use `LoginOptions` wrapper class (KISS).
