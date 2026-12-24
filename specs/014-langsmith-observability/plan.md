# Implementation Plan: LangSmith Tracing & Observability

**Branch**: `014-langsmith-observability` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

Add opt-in, privacy-safe, end-to-end LangSmith tracing and observability across all three `bhookh` entrypoints—single-shot CLI (`bhookh compare`), interactive REPL (`bhookh chat`), and Web PWA (`bhookh serve`)—plus lightweight thumbs up/down result feedback in the Web PWA linked directly to comparison traces:

1. **Explicit, `os.environ`-free tracing core (`src/bhookh/observability/`)**: A new UI-agnostic core package using `langsmith.tracing_context(...)` with a managed custom `langsmith.Client` (defaulting to APAC `https://apac.api.smith.langchain.com` and LangSmith Agent Addressing `ls.agent_address("bhookh", env)`), `langsmith.uuid7()` root run IDs, explicit bounded `client.flush(timeout=5.0)` on CLI/REPL/server shutdown, and deterministic `ls.tracing_context(enabled=False)` suppression when tracing is off.
2. **Privacy-by-default redaction & fail-fast configuration (`src/bhookh/observability/anonymizer.py`, `src/bhookh/config.py`)**: Typed LangSmith settings on `BhookhSettings` (disabled by default; fail-fast validation when enabled, including missing key, malformed endpoint, invalid agent/environment, and conflicting legacy `LANGSMITH_PROJECT`/`LANGCHAIN_PROJECT`/`LANGCHAIN_SESSION` variables) paired with a layered `create_anonymizer(..., max_depth=24)` pipeline scrubbing secrets and Indian PII across all run surfaces (and feedback comments) while preserving non-PII debugging fields, plus an opt-in `LANGSMITH_HIDE_INPUTS`/`LANGSMITH_HIDE_OUTPUTS` escape hatch.
3. **Trace enrichment, threads & Web PWA feedback (`src/bhookh/agent/`, `src/bhookh/cli/`, `src/bhookh/web/`)**: Consistent operation names (`bhookh.compare`, stage nodes, and deterministic helper spans), searchable tags and non-PII outcome metadata (with exact `str(Decimal)` savings and label-only delivery addresses), `thread_id` propagation across `chat` turns and per-tab Web PWA sessions, SSE `trace_id` emission on terminal `result` frames, `POST /api/feedback` calling `client.create_feedback(..., trace_id=..., address=...)` off the event loop, conditional PWA thumbs up/down + optional 500-char comment UI, and strict offline-safe test isolation in `tests/conftest.py`.

## Technical Context

**Language/Version**: Python 3.12+ (managed with `uv`)

**Primary Dependencies**:
- Existing runtime stack (pinned/verified in worktree `.venv` via [research.md](./research.md)): `langchain==1.7.0`, `langchain-core==1.9.5`, `langgraph==1.3.4`, `langchain-google-genai==4.6.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `starlette==1.10.0`, `sse-starlette>=2.2.0`, `typer>=0.15.0`, `rich>=13.9.0`, `mcp>=1.9.0`, `httpx>=0.28.1`, `uuid-utils==1.3.0`.
- **Direct Dependency Declaration (`langsmith>=0.14.9`)**: Promote `langsmith>=0.14.9` (already locked at `0.18.0` in `uv.lock` as a transitive dependency of `langchain`/`langgraph`) to an explicit direct dependency in `pyproject.toml` `dependencies`.
  - *Justification (Constitution Technical Constraints — Dependency Discipline)*: `src/bhookh/observability/` directly imports `langsmith` (`Client`, `tracing_context`, `agent_address`, `uuid7`, `trace`, `anonymizer.create_anonymizer`, `anonymizer.DEFAULT_SECRET_RULES`). Declaring `langsmith>=0.14.9` explicitly prevents fragile reliance on transitive dependency resolution while introducing **zero** new third-party packages to the lockfile (`0.18.0` is already installed and verified offline in `.venv`; `>=0.14.9` establishes the minimum floor supporting `agent_address` and modern `create_anonymizer`).

**Storage**: No new persistent database or local file storage. Configuration loads via `BhookhSettings` (shell env + optional gitignored `.env`); Web PWA per-tab session IDs live ephemerally in browser `sessionStorage`.

**Testing**: `pytest` + `pytest-asyncio` (100% offline, deterministic, zero outbound telemetry via mocked `requests.Session` and `tests/conftest.py` isolation), plus `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`, and `gitleaks` pre-commit scanning.

**Target Platform**: Linux / cross-platform Python CLI (`bhookh compare`, `bhookh chat`, `bhookh serve`) and mobile-first browser Web PWA (`src/bhookh/web/static/`).

**Project Type**: Single Python `src/` package (`hatchling` wheel packaging `src/bhookh` including static web assets).

**Performance Goals**:
- Zero runtime/network overhead when `LANGSMITH_TRACING=false` (default).
- Bounded exit flush (`timeout=5.0` seconds) on CLI `compare`, CLI `chat` exit, and ASGI server shutdown so short-lived CLI processes never drop traces on normal exit and never hang indefinitely during observability outages.
- Non-blocking Web PWA feedback (`POST /api/feedback` completes in `<2s` UX target via `asyncio.to_thread` + background multipart batching on `Client.create_feedback`).

**Constraints**:
- Zero `os.environ` mutation at runtime.
- Strict Phase 1 read-only safety policy (`src/bhookh/mcp/policy.py`) untouched; zero new mutation/order capabilities.
- Strict secret hygiene (`LANGSMITH_API_KEY` stored as `SecretStr`, never logged/printed/rendered/exported).
- Exact `Decimal` monetary arithmetic preserved end-to-end (`savings_inr` serialized as exact decimal `str`, never `float`).
- Zero external MCP server instrumentation (client-side tool calls only).
- Zero unresolved `NEEDS CLARIFICATION` items (all technical unknowns resolved via offline spikes in [research.md](./research.md)).

**Scale/Scope**: Single-user local CLI and local Web PWA (`127.0.0.1`), supporting concurrent multi-tab Web PWA comparisons with per-request `ContextVar` isolation and multi-turn interactive `chat` threads. Scope covers LangSmith Phases 1–3 (tracing, redaction, enrichment/threads, and Web PWA feedback); dashboards/alerts (Phase 4) and evaluators/datasets/sampling (Phase 5) are explicitly out of scope.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design. Verified against **Constitution v1.1.0** (ratified 2026-12-19, last amended 2026-12-22).*

### Pre-Design Gate (Before Phase 0 Research)

| Principle | Status | Notes |
|---|---|---|
| **I. Simplicity First** | PASS | Reuses native `langsmith` primitives (`tracing_context`, `Client`, `agent_address`, `create_anonymizer`, `DEFAULT_SECRET_RULES`, `create_feedback`) and `langchain-google-genai`'s native token metadata; no custom tracing transport, no custom pricing tables, no env-var fallback chains, and no speculative default-off flags or mode-multiplexing booleans. |
| **II. Explicit Over Implicit & Fail-Fast** | PASS | Single configuration source (`BhookhSettings` via `pydantic-settings`), resolved **once** at composition roots (`cli/compare_cmd.py`, `cli/serve_cmd.py`) and passed explicitly inward as required parameters (zero `= None` dependency defaults or lazy `settings or get_settings()` fallbacks). Explicit `ls.tracing_context` (zero `os.environ` mutation) and eager fail-fast validation when `LANGSMITH_TRACING=true` (including legacy `LANGSMITH_PROJECT`/`LANGCHAIN_PROJECT`/`LANGCHAIN_SESSION` conflict detection). |
| **III. Strict Read-Only Safety & Secret Hygiene** | PASS | Read-only MCP deny policy untouched; `langsmith_api_key` uses `SecretStr`; layered regex anonymizer redacts credentials/tokens/Indian PII (including `formatted_address` and `building_or_society`) across inputs, outputs, errors, metadata, and feedback comments; monetary `savings_inr` serialized as `str(Decimal)`. |
| **IV. Clean Layering & Modular Maintainability** | PASS | New `src/bhookh/observability/` package is strictly UI-agnostic (never imports from `cli/` or `web/`); `ComparisonResult` domain model stays free of `trace_id`; `models/` and `mcp/` stay free of LangSmith imports. |
| **V. Test-First (TDD) & Deterministic Testing** | PASS | Strict Red–Green–Refactor plan; zero test-only optional parameters or DI hooks in production signatures (tests pass fakes for already-required parameters or `monkeypatch.setattr` at real module boundaries); `tests/conftest.py` enforces 100% offline isolation by stripping all LangSmith/LangChain env vars, clearing `langsmith.utils` LRU caches, and resetting the managed client singleton. |
| **VI. Static Code Quality & Documentation** | PASS | Full Python 3.12+ annotations (`ty check`), Google-style docstrings (`pydoclint src`), `ruff check` & `ruff format --check`, plus `.env.example` and `README.md` updates. |
| **Dependency Discipline** | PASS | Explicit `langsmith>=0.14.9` declaration justified in Technical Context above (already locked at `0.18.0` in `uv.lock`; zero new third-party packages added). |

### Post-Design Re-Check (After Phase 1 Design & `origin/main` Alignment)

All Phase 1 artifacts—[research.md](./research.md), [data-model.md](./data-model.md), [contracts/observability-api.md](./contracts/observability-api.md), [contracts/web-feedback-api.md](./contracts/web-feedback-api.md), and [quickstart.md](./quickstart.md)—were verified against **Constitution v1.1.0** Principles I–VI and post-`015-explicit-signatures-cleanup` / `014-address-identity` / `014-remove-model-temperature` signatures on `origin/main`:
- **Status**: **PASS** with zero unjustified violations.
- **Explicit Dependency Wiring Verified**: `settings: BhookhSettings` and `model_name: str` are resolved once at composition roots (`compare_command`, `chat_command`, `serve_command`) and passed explicitly to `_execute_comparison`, `run_comparison`, `create_web_app`, `stream_comparison`, `comparison_tracing_context`, `get_tracing_client`, `build_agent_address`, and `record_user_feedback` with zero `= None` dependency defaults, zero lazy `settings or get_settings()` fallbacks, and zero test-only DI hooks.
- Intentional fault-isolation boundaries (swallowing observability transport/flush errors at the `observability/tracing.py` boundary per FR-007/FR-008 so comparisons and CLI `--json` output never break) are explicitly documented in the Complexity Tracking table below with narrow exception scopes and inline rationales.

## Project Structure

### Documentation (this feature)

```text
specs/014-langsmith-observability/
├── spec.md                              # Feature specification (FR-001..FR-021, SC-001..SC-008)
├── research.md                          # Phase 0 offline SDK spike findings & decisions
├── plan.md                              # This file (Phase 1 implementation plan)
├── data-model.md                        # Phase 1 entities, schemas, validation & state machines
├── quickstart.md                        # Phase 1 runnable validation & operational guide
├── contracts/
│   ├── observability-api.md             # Config, observability Python API, trace taxonomy & privacy contract
│   └── web-feedback-api.md              # SSE trace_id extension, POST /api/feedback & PWA UI contract
└── checklists/
    └── requirements.md                  # Spec quality checklist
```

### Source Code (repository root)

```text
pyproject.toml                           # EDIT: declare direct dependency langsmith>=0.14.9
.env.example                             # EDIT: document LangSmith APAC/agent/privacy env vars & conflict rule
README.md                                # EDIT: add Observability (LangSmith) setup & troubleshooting section

src/bhookh/
├── config.py                            # EDIT: add LangSmith fields, defaults & fail-fast @model_validator
├── observability/                       # NEW: UI-agnostic core observability package
│   ├── __init__.py                      # NEW: clean public re-exports
│   ├── anonymizer.py                    # NEW: create_bhookh_anonymizer() + redact_text()
│   └── tracing.py                       # NEW: managed Client, comparison_tracing_context(), flush_tracing(), record_user_feedback()
├── agent/
│   ├── graph.py                         # EDIT: integrate comparison_tracing_context + run_config + handle.record_outcome()
│   └── nodes.py                         # EDIT: wrap resolve_delivery_location & compute_winner_and_savings in ls.trace() spans
├── cli/
│   ├── compare_cmd.py                   # EDIT: fail-fast config check, entrypoint/thread_id wiring, finally flush_tracing(5.0)
│   └── serve_cmd.py                     # EDIT: eager fail-fast config check on server startup
└── web/
    ├── models.py                        # EDIT: CompareRequest.session_id, CompareProgressEvent.trace_id, FeedbackRequest/Response
    ├── streaming.py                     # EDIT: wrap graph.astream in comparison_tracing_context, emit trace_id on result event
    ├── app.py                           # EDIT: add POST /api/feedback route + ASGI lifespan flush_tracing(5.0)
    └── static/
        ├── index.html                   # EDIT: add hidden-by-default feedback bar above #disclaimer-box
        ├── app.js                       # EDIT: per-tab sessionStorage session_id, feedback UI state machine & POST /api/feedback
        ├── styles.css                   # EDIT: compact accessible feedback bar styles (light & dark themes)
        └── sw.js                        # EDIT: bump CACHE_NAME "bhookh-shell-v5" -> "bhookh-shell-v6"

tests/
├── conftest.py                          # EDIT: strip LANGSMITH_*/LANGCHAIN_* env vars, clear LRU caches, reset tracing client
├── unit/
│   ├── test_observability_config.py     # NEW: defaults, APAC endpoint, 4 standard envs, workspace_id, fail-fast & legacy conflicts
│   ├── test_observability_anonymizer.py # NEW: secret/PII redaction, escaped JSON, AIza pre-rule, non-PII preservation, max_depth=24
│   ├── test_observability_tracing.py    # NEW: tracing_context, uuid7, agent_address, flush(5.0), hide_inputs/outputs, fault isolation
│   └── test_web_streaming.py            # EDIT: accept config in _FakeGraph.astream; test SSE trace_id on/off & session_id -> thread_id
├── contract/
│   ├── test_web_api.py                  # EDIT: accept config in _FakeGraph.astream; verify existing SSE/status contracts unchanged
│   └── test_web_feedback_api.py         # NEW: POST /api/feedback 200/422/502/503, comment redaction, address= passing, lifespan flush
└── integration/
    └── test_observability_e2e.py        # NEW: mocked requests.Session E2E for CLI compare, CLI chat thread, Web PWA concurrent tabs
```

**Structure Decision**: Retain the single-package `src/bhookh/` layout matching repository conventions. Isolate all LangSmith SDK interactions inside a dedicated, UI-agnostic `src/bhookh/observability/` package (`anonymizer.py` + `tracing.py`) so `models/`, `mcp/`, `auth/`, `cli/`, and `web/` remain cohesive, independently testable, and free of cross-layer coupling (Constitution Principle IV).

### Concrete File-by-File Change Map

| File | Action | Concrete Responsibilities |
|---|---|---|
| `pyproject.toml` | EDIT | Add `"langsmith>=0.14.9"` to `[project].dependencies`. |
| `src/bhookh/config.py` | EDIT | Add `DEFAULT_LANGSMITH_ENDPOINT`, `DEFAULT_LANGSMITH_AGENT_ID`, `DEFAULT_LANGSMITH_AGENT_ENVIRONMENT`, 8 typed LangSmith fields on `BhookhSettings` (including `langsmith_workspace_id`), plus 3 `exclude=True` legacy conflict fields (`langsmith_project`, `langchain_project`, `langchain_session`). In `_normalize_values` (`mode="before"`), always lowercase `langsmith_agent_environment`, drop/ignore invalid or blank `langsmith_*` overrides when `langsmith_tracing` is falsy, and preserve explicit blank `langsmith_agent_id=""` when `langsmith_tracing` is truthy; enforce fail-fast `@model_validator(mode="after")` strictly when `langsmith_tracing is True`. |
| `src/bhookh/observability/__init__.py` | NEW | Export public API: `ComparisonEntrypoint`, `ComparisonTraceHandle`, `TracingDisabledError`, `build_agent_address`, `comparison_tracing_context`, `create_bhookh_anonymizer`, `flush_tracing`, `get_tracing_client`, `record_user_feedback`, `redact_text`, `reset_tracing_client`. |
| `src/bhookh/observability/anonymizer.py` | NEW | Define compiled pre-rules (greedy `\bAIza...`, escaped-quote JSON secrets, and OAuth URL `[?&]code=...` while preserving JSON `"code"` coupon codes), compose with `langsmith.anonymizer.DEFAULT_SECRET_RULES` and Indian PII rules (phones, emails, structured/free-text addresses including `formatted_address`, `building_or_society`, and `display_name` building suffixes, PIN codes, GPS coordinates) via `create_anonymizer(rules, max_depth=24)`. Expose `create_bhookh_anonymizer()` and `redact_text(text: str) -> str`. |
| `src/bhookh/observability/tracing.py` | NEW | Manage process-level `langsmith.Client` cache keyed by immutable config signature (`get_tracing_client`, `flush_tracing(timeout=5.0)`, `reset_tracing_client`), `TracingDisabledError`, `build_agent_address(settings)`, `ComparisonTraceHandle` (`trace_id`, `thread_id`, `run_config`, `record_outcome`), `comparison_tracing_context(*, settings, entrypoint, model_name, has_address_override, thread_id=None)` nesting `ls.trace("bhookh.compare", ...)` inside `ls.tracing_context(...)`, and `record_user_feedback(...)` calling `client.create_feedback(..., key="user_rating", trace_id=..., address=...)` with comment redaction. |
| `src/bhookh/agent/graph.py` | EDIT | Extend `run_comparison(query, *, swiggy_address_id, zomato_address_id, address_hint_override, model_name, settings, entrypoint, thread_id)` with required keyword-only `entrypoint: ComparisonEntrypoint` and `thread_id: str | None` (matching Constitution v1.1.0 explicit signature discipline). Enter `comparison_tracing_context(..., has_address_override=bool(swiggy_address_id or zomato_address_id or address_hint_override))`, pass `config=handle.run_config` to `graph.ainvoke(...)`, and invoke `handle.record_outcome(result)` before exiting. |
| `src/bhookh/agent/nodes.py` | EDIT | Wrap deterministic helper calls in `ls.trace("bhookh.resolve_delivery_location", run_type="chain")` and `ls.trace("bhookh.compute_winner_and_savings", run_type="chain")` (no-op when tracing disabled), keeping `src/bhookh/mcp/addresses.py` and `src/bhookh/models/comparison.py` free of LangSmith imports. |
| `src/bhookh/cli/compare_cmd.py` | EDIT | Resolve `settings = get_settings()` **once** at each composition root (`compare_command` and `chat_command`) with clean `ValidationError` fail-fast handling (`typer.Exit(code=1)`), and pass `settings`, `entrypoint`, and `thread_id` explicitly into `_execute_comparison(...)` (removing its internal `get_settings()` call per Constitution v1.1.0). Pass `entrypoint="cli", thread_id=None` in `compare_command` and flush via `flush_tracing(timeout=5.0)` in `finally:`; generate one `thread_id = str(ls.uuid7())` in `chat_command`, reuse across turns with `entrypoint="chat"`, and flush in `finally:` on `/exit`, `EOFError`, or `KeyboardInterrupt`. Never print trace logs to stdout (protecting `--json`). |
| `src/bhookh/cli/serve_cmd.py` | EDIT | Already resolves `settings = get_settings()` before `create_web_app` / `uvicorn.run`; catch `ValidationError` on `get_settings()` so tracing misconfiguration fails fast at `bhookh serve` startup with an actionable error message and exit code 1 (FR-005). |
| `src/bhookh/web/models.py` | EDIT | Add `session_id: str | None = None` (`Field(default=None, max_length=128)`, trimmed, empty → `None`) to `CompareRequest` (alongside existing `addresses: PlatformAddressSelection` and `address_hint`, keeping `extra="forbid"`); add `trace_id: str | None = None` to `CompareProgressEvent`; add `FeedbackRequest` (`trace_id: UUID`, `score: Literal[0, 1]`, `comment: str | None = Field(default=None, max_length=500)`) and `FeedbackResponse` (`status: Literal["recorded"] = "recorded"`, `feedback_id: str`). |
| `src/bhookh/web/streaming.py` | EDIT | Use the already-required `settings` and `model_name` parameters on `stream_comparison(request, *, model_name, settings)` to enter `comparison_tracing_context(settings=settings, entrypoint="web", model_name=model_name, thread_id=request.session_id, has_address_override=bool(request.addresses.swiggy or request.addresses.zomato or request.address_hint))` around `graph.astream(initial_state, config=handle.run_config, stream_mode="updates")`; call `handle.record_outcome(final_result)` and emit `trace_id=handle.trace_id` on the terminal `event == "result"` frame only. |
| `src/bhookh/web/app.py` | EDIT | Attach Starlette `lifespan` async context manager calling `await asyncio.to_thread(flush_tracing, timeout=5.0)` on shutdown; register `Route("/api/feedback", submit_feedback, methods=["POST"])` using the already-injected `settings` parameter on `create_web_app(*, settings, model_name)` to validate `FeedbackRequest`, return `503` when tracing is disabled, offload `record_user_feedback` via `asyncio.to_thread`, and return `200` (`FeedbackResponse`) or sanitized `502` on upstream failure. |
| `src/bhookh/web/static/*` | EDIT | `index.html`: add `#feedback-bar` (`class="hidden"`) directly above `#disclaimer-box` (below `#results-section`, cleanly separated from `#resolved-address-bar` and `#address-mismatch-banner`). `app.js`: persist per-tab `session_id` in `sessionStorage` (`crypto.randomUUID()`), include `session_id` in `POST /api/compare` alongside `addresses` and `address_hint`, track `state.lastTraceId` and `state.feedbackSubmittedFor`, toggle `#feedback-bar` when `trace_id` is present, reset on new search, and handle submit/confirmation/error states cleanly. `styles.css`: compact accessible feedback styles. `sw.js`: bump `CACHE_NAME` from `"bhookh-shell-v5"` to `"bhookh-shell-v6"`. |
| `tests/conftest.py` | EDIT | Extend `autouse=True` fixture to delete all 17 `LANGSMITH_*`/`LANGCHAIN_*`/`HOSTED_LANGSERVE_PROJECT_NAME` env vars, clear `langsmith.utils` LRU caches (`get_tracer_project`, `get_env_var` if cached), and call `reset_tracing_client()`. |
| `tests/contract/test_web_api.py` & `tests/unit/test_web_streaming.py` | EDIT | Update `_FakeGraph.astream` in both files to accept `config: dict[str, Any] | None = None` matching LangGraph's real `CompiledStateGraph.astream` signature (verified in [research.md](./research.md) §1). |
| `.env.example` & `README.md` | EDIT | Add commented LangSmith variables (APAC default, US/EU examples, `bhookh` agent + `local`/`production` environments, optional workspace ID, `LANGSMITH_HIDE_INPUTS`/`LANGSMITH_HIDE_OUTPUTS`), document legacy project-var conflict rule, and explain one-time LangSmith UI setup (FR-021). |

## Architecture & Key Design Decisions

All core architectural mechanisms below incorporate verified offline spike findings from [research.md](./research.md). Detailed contracts and entity schemas live in [data-model.md](./data-model.md), [contracts/observability-api.md](./contracts/observability-api.md), and [contracts/web-feedback-api.md](./contracts/web-feedback-api.md).

### 1. Explicit Tracing Without `os.environ` Mutation

- **Single activation primitive**: Every comparison runs inside `comparison_tracing_context(*, settings, entrypoint, model_name, has_address_override, thread_id=None)`, which wraps `langsmith.tracing_context(...)` and (when enabled) an outer `langsmith.trace("bhookh.compare", ...)` root run:
  - **When `settings.langsmith_tracing is False`**: enters `ls.tracing_context(enabled=False)` and yields `ComparisonTraceHandle(trace_id=None, thread_id=None, run_config={})`. This deterministically blocks any ambient shell `LANGSMITH_TRACING=true` or `LANGCHAIN_TRACING_V2=true` variable from silently exporting traces (verified in [research.md](./research.md) §1).
  - **When `settings.langsmith_tracing is True`**: obtains the managed `langsmith.Client` (configured with `api_url=settings.langsmith_endpoint`, `api_key=settings.langsmith_api_key.get_secret_value()`, optional `workspace_id=settings.langsmith_workspace_id`, `anonymizer=create_bhookh_anonymizer()`, `hide_inputs=settings.langsmith_hide_inputs`, `hide_outputs=settings.langsmith_hide_outputs`), constructs `address = ls.agent_address(settings.langsmith_agent_id, settings.langsmith_agent_environment)`, generates `root_run_id = ls.uuid7()`, resolves `resolved_thread_id = thread_id or str(ls.uuid7())`, enters `ls.tracing_context(...)`, and nests `ls.trace("bhookh.compare", run_type="chain", run_id=root_run_id, client=client)` inside it:
    ```python
    with ls.tracing_context(
        enabled=True,
        client=client,
        address=address,
        tags=pre_run_tags,
        metadata=pre_run_metadata,
    ), ls.trace(
        "bhookh.compare",
        run_type="chain",
        run_id=root_run_id,
        client=client,
    ) as root_run:
        yield ComparisonTraceHandle(...)
    ```
  - **Never pass `project_name`**: `bhookh` addresses runs exclusively via `address=ls.agent_address(...)` (never `project_name`), preventing `LangSmithUserError` same-level conflicts.
- **UUIDv7 root ID (`langsmith.uuid7()`)**: Always generate `root_run_id` with `langsmith.uuid7()` (which returns a stdlib `uuid.UUID`, accepted by `RunTree` and `ls.trace`), **never** raw `uuid_utils.uuid7()` (which failed Pydantic v2 `uuid_type` validation in Spike §1 and broke parent-child indexing).
- **Concurrent Web PWA isolation**: `ls.tracing_context` uses Python `ContextVar`s; Spike §1 verified both parallel fan-out (`swiggy_node` + `zomato_node` sharing one `trace_id`) and Starlette SSE async-generator teardown across tasks with zero `ContextVar.reset` errors or cross-request contamination.

### 2. Configuration Precedence & Fail-Fast Legacy Conflict Handling

- **Single Source of Truth**: `BhookhSettings` reads both process environment variables and `.env` (shell overrides `.env`, `.env` overrides defaults), eliminating silent `.env` drops (FR-002).
- **APAC & Agent Defaults**: Defaults to `https://apac.api.smith.langchain.com`, `langsmith_agent_id="bhookh"`, and `langsmith_agent_environment="local"`, accepting all four LangSmith standard environments (`local`, `development`, `staging`, `production`) with `local` and `production` documented as primary operational environments (FR-003, FR-004).
- **Eager fail-fast when enabled; silent when disabled (FR-005, Edge Case 1)**:
  - When `langsmith_tracing=False`: missing `LANGSMITH_API_KEY`, incomplete tracing values, or leftover legacy project variables (`LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, `LANGCHAIN_SESSION`) are ignored cleanly so default usage is never blocked.
  - When `langsmith_tracing=True`: `@model_validator(mode="after")` validates synchronously at settings construction time:
    1. `langsmith_api_key` is present and non-blank.
    2. `langsmith_endpoint` is a valid `http://` or `https://` URL (trailing `/` stripped).
    3. `langsmith_agent_id` is non-blank and `ls.agent_address(langsmith_agent_id, langsmith_agent_environment)` succeeds (enforcing valid DNS-label agent IDs and standard environments).
    4. None of the excluded legacy project variables (`LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, `LANGCHAIN_SESSION`) are set to a non-empty value—preventing confusing mixed configuration and satisfying FR-005 & SC-003.

### 3. Trace Hierarchy, Operation Names, Outcome Enrichment & Threads

- **Unified Run Hierarchy**: Nesting `ls.trace("bhookh.compare", run_type="chain", run_id=root_run_id, client=client)` inside `ls.tracing_context(...)` establishes `bhookh.compare` as the single root trace (`trace_id == str(root_run_id)`), and passing `run_config = {"metadata": {"thread_id": resolved_thread_id}}` (omitting `run_id` to avoid colliding with the outer `ls.trace` root) into `graph.ainvoke(...)` and `graph.astream(..., stream_mode="updates")` nests the compiled LangGraph workflow, its stage nodes (`parse_query`, `swiggy_node`, `zomato_node`, `synthesize`), nested `create_agent()` LLM and client-side MCP tool spans, and named deterministic helper spans (`bhookh.resolve_delivery_location`, `bhookh.compute_winner_and_savings`, via `ls.trace(..., run_type="chain")` inside `src/bhookh/agent/nodes.py`) cleanly underneath with uniform `trace_id`, `address`, and `thread_id`.
- **Searchable Tags & Non-PII Outcome Metadata (FR-010, FR-011)**:
  - Pre-run tags (`entrypoint:<cli|chat|web>`, `env:<env>`, `model:<model>`) and pre-run metadata (`app`, `app_version`, `entrypoint`, `model`, `thread_id`, `has_address_override`) attach via `ls.tracing_context`.
  - Once `ComparisonResult` is assembled (before `comparison_tracing_context` exits), `handle.record_outcome(result)` calls `root_run.add_tags(...)` and `root_run.add_metadata(...)` **in-memory** on the active `RunTree`, so `ls.trace` submits a single non-blocking background multipart patch containing `dotted_order` and `address` (avoiding `client.update_run(...)` without `dotted_order`, which falls back to a synchronous blocking `PATCH /runs/{id}` that can race ahead of the multipart queue with a `404` and omits `address`). Outcome enrichment adds:
    - Post-run tags: `intent:<query_intent>`, plus `platform:swiggy` / `platform:zomato` for queried platforms.
    - Post-run metadata: `address_label` (label-only from `ResolvedAddress.label`, never `display_name`/`formatted_address`/`badge`), `query_intent`, `winner` (`"swiggy" | "zomato" | "tie" | None`), `savings_inr` (exact `str(Decimal)` or `None`, never `float`), `swiggy_status`, `zomato_status`, `clarification_needed`.
  - Any unexpected SDK error inside `record_outcome` is caught and logged so outcome enrichment never crashes a completed comparison (FR-008).
- **Session Thread Grouping (FR-012)**:
  - `compare`: fresh `str(ls.uuid7())` per invocation.
  - `chat`: single `thread_id = str(ls.uuid7())` created at `chat_command` startup and reused across all turns and child runs in that REPL session.
  - `serve` (Web PWA): `app.js` generates one UUID per browser tab stored in `sessionStorage` (`bhookh_tab_session_id`), sending it as `CompareRequest.session_id`, which `stream_comparison` forwards as `thread_id` (falling back to a fresh `str(ls.uuid7())` if omitted by direct API callers).
- **Automatic Token & Cost Visibility (FR-013)**: Uses `langchain-google-genai 4.6.0`'s native `_get_ls_params()` (`ls_provider="google_genai"`, stripped `ls_model_name`) and `AIMessage.usage_metadata` (`input_tokens`, `output_tokens`, `total_tokens`, cached/reasoning details) with zero custom token plumbing.

### 4. Privacy-Safe Layered Anonymizer & Escape Hatch

- **Layered Rule Order (`create_bhookh_anonymizer`, `max_depth=24`)**:
  1. *Pre-rules* fixing two `langsmith 0.18.0` edge cases caught in Spike §3: greedy `\bAIza[0-9A-Za-z_-]{30,}\b` (preventing trailing-char leakage past 39 chars), escaped-quote JSON secret fields (`access_token`, `refresh_token`, `client_secret`, `authorization_code`, `auth_code`, `api_key`, `auth_token`, `password`), and OAuth redirect URL query parameter `[?&]code=...` — explicitly **NOT** bare JSON `"code"` so `CouponApplied.code` (e.g. `{"code": "FLAT150"}`) remains 100% readable per FR-015/SC-004.
  2. *LangSmith `DEFAULT_SECRET_RULES`* (Anthropic, OpenAI, LangSmith `lsv2_*`, AWS, GitHub, Google, JWT, PEM, `Authorization`/`Bearer`, URL credentials, contextual `KEY=value`).
  3. *`bhookh` Indian PII rules*: Indian phones (`+91`/`0`-prefixed, 5+5 formatted, and contextual `phone`/`mobile`/`contact`/`tel`/`whatsapp`—avoiding bare 10-digit Swiggy/Zomato IDs), email addresses, structured address JSON keys (`formatted_address`, `building_or_society`, `addressLine`, `fullAddress`, `house_no`, `flat_no`, `door_no`, etc., plus scrubbing the ` — <building>` suffix of `display_name`), digit-anchored free-text house/flat/door/unit patterns (preserving `"House of Biryani"`, `"Flat White Cafe"`, `"Roomali Roti"`), street/floor/sector patterns, contextual 6-digit Indian PIN codes (preserving bare 6-digit restaurant IDs and INR decimals), and high-precision GPS coordinate fields (`lat`/`lng`/`latitude`/`longitude` with `>=3` decimal places).
- **All 5 Redaction Surfaces**: `Client` applies `anonymizer` across `inputs`, `outputs`, `error`, and `metadata`. Because `Client._hide_run_error` and `_hide_run_metadata` always invoke `self._anonymizer`, `anonymizer=create_bhookh_anonymizer()` is **always** attached even when `LANGSMITH_HIDE_INPUTS=true` and/or `LANGSMITH_HIDE_OUTPUTS=true`. Additionally, because `Client.create_feedback` bypasses `client._anonymizer`, `record_user_feedback` explicitly runs `redact_text(comment)` prior to submission.
- **Documented Escape-Hatch Tradeoff**: Setting `LANGSMITH_HIDE_OUTPUTS=true` strips `outputs` (including `usage_metadata`), which disables LangSmith's automatic token/cost rollups while preserving trace structure, timings, tags, and non-PII metadata. Documented clearly in [quickstart.md](./quickstart.md) and `README.md`.

### 5. Bounded Explicit Flushing & Fault Isolation

- **Explicit `client.flush(timeout=5.0)` (NOT `wait_for_all_tracers()`)**: Source inspection of `langchain-core 1.9.5` proved `wait_for_all_tracers()` only flushes LangSmith's global `rt._CLIENT` and is a no-op for custom `Client` instances. Therefore `flush_tracing(timeout=5.0)` directly flushes the managed `Client` with a bounded 5-second timeout:
  - CLI `compare`: invoked in a `finally:` block around `asyncio.run(...)`.
  - CLI `chat`: invoked in a `finally:` block around the REPL loop.
  - Web PWA `serve`: invoked in the Starlette ASGI `lifespan` shutdown hook via `await asyncio.to_thread(flush_tracing, timeout=5.0)` to drain both traces and queued `/api/feedback` multipart batches.
- **Fault isolation**: Flushing and background tracing errors are caught and logged at the `observability/tracing.py` boundary (`logging.getLogger(__name__)` → stderr only, never stdout) so LangSmith outages never crash comparisons, hang CLI exits, or corrupt `bhookh compare --json`.

### 6. Web PWA Feedback Flow (`POST /api/feedback` + SSE + UI)

- **SSE `result` frame extension**: `CompareProgressEvent` gains `trace_id: str | None = None`, populated **only** on the terminal `event == "result"` frame when tracing is enabled (keeping `ComparisonResult` pure and preserving backward compatibility for all existing SSE consumers).
- **Non-blocking `POST /api/feedback`**: Validates `FeedbackRequest` (`trace_id: UUID`, `score: Literal[0, 1]`, `comment: str | None` max 500 chars), returns `503` when tracing is disabled, redacts `comment` via `redact_text`, and invokes `await asyncio.to_thread(client.create_feedback, key="user_rating", score=..., comment=..., trace_id=..., address=agent_address)`. Passing `address=` satisfies LangSmith `0.18.0`'s locator gate with zero deprecation warnings and enables background multipart batching (Spike §4).
- **PWA UI & Service Worker**: `#feedback-bar` remains completely hidden (`class="hidden"`) when `trace_id` is absent/null. When present, users click thumbs up/down (with an optional 500-char comment input and submit button), see immediate confirmation (`"Thanks for your feedback!"`), and duplicate submits for the same `trace_id` are disabled until a new search starts. Failures display a non-blocking inline notice without clearing comparison cards. Bump `sw.js` `CACHE_NAME` from `"bhookh-shell-v5"` to `"bhookh-shell-v6"` (existing `POST` bypass on `sw.js:38` and `_ApiNoStoreMiddleware` already cover `/api/feedback`).

### 7. Offline-Safe Test Isolation

- `tests/conftest.py` extends its `autouse=True` fixture to:
  1. Delete all 17 `LANGSMITH_*`, `LANGCHAIN_*`, and `HOSTED_LANGSERVE_PROJECT_NAME` env vars.
  2. Clear `langsmith.utils` LRU caches (`get_tracer_project.cache_clear()`, and `get_env_var.cache_clear()` if present).
  3. Call `reset_tracing_client()` so no cached `Client` leaks across tests.
- Offline tests using `auto_batch_tracing=True` supply a mocked `requests.Session` and a complete static `info` dict containing `batch_ingest_config` (`size_limit`, `size_limit_bytes`, `scale_up_qsize_trigger`, `scale_up_nthreads_limit`, `scale_down_nempty_trigger`) as verified in [research.md](./research.md) §5, guaranteeing zero real network calls and zero background-thread `KeyError`s.

## Complexity Tracking

> Only justified deviations from strict fail-fast / simplicity rules are recorded here. Zero Constitution violations exist.

| Intentional Boundary Handling | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Catching observability transport/timeout errors in `flush_tracing()` and `handle.record_outcome()` (`src/bhookh/observability/tracing.py`) | FR-007 & FR-008 mandate that LangSmith network outages, HTTP 5xx responses, or slow flush timeouts MUST NEVER crash a completed price comparison, hang CLI exit indefinitely, or corrupt `--json` stdout. | Letting `LangSmithError` / `requests.RequestException` / `TimeoutError` propagate from observability hooks would turn third-party telemetry outages into broken user food comparisons. |
| Excluded legacy conflict fields (`langsmith_project`, `langchain_project`, `langchain_session`) on `BhookhSettings` (`src/bhookh/config.py`) | FR-005 & SC-003 require failing fast when legacy project variables are set in *either* `.env` or `os.environ` while `LANGSMITH_TRACING=true`, yet ignoring them cleanly when `LANGSMITH_TRACING=false`. | Inspecting `os.environ` manually would miss `.env`-defined legacy variables and break `pydantic-settings`'s Single Source of Truth (and test `env_file=None` isolation). |
| Returning `502` with sanitized detail on `POST /api/feedback` upstream failure (`src/bhookh/web/app.py`) | FR-020 requires non-blocking, secret-free error handling in the Web PWA when LangSmith rejects or fails a feedback request, keeping comparison results usable. | Returning raw tracebacks or unhandled 500s could leak API URLs/headers or break JSON error parsing in `app.js`. |
