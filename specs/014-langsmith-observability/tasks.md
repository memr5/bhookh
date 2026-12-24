---

description: "Actionable, dependency-ordered task list for LangSmith Tracing & Observability"
---

# Tasks: LangSmith Tracing & Observability (`014-langsmith-observability`)

**Input**: Design documents from `/specs/014-langsmith-observability/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/observability-api.md](./contracts/observability-api.md), [contracts/web-feedback-api.md](./contracts/web-feedback-api.md), [quickstart.md](./quickstart.md)

**Tests**: MANDATORY per Constitution v1.1.0 Principle V (strict Red–Green–Refactor TDD). Write and observe every test task failing before implementing its corresponding production code. Zero test-only optional parameters or DI hooks in production signatures—tests MUST pass explicit fakes for already-required parameters or patch real module boundaries via `monkeypatch.setattr`.

**Constitution v1.1.0 Compliance**:
- **Single Config Resolution (Principle II)**: Resolve `settings = get_settings()` once at composition roots (`src/bhookh/cli/compare_cmd.py`, `src/bhookh/cli/serve_cmd.py`) and pass explicitly inward via required keyword-only parameters (no `= None` dependency defaults, no `settings or get_settings()` fallbacks).
- **Zero `os.environ` Mutation (Principle II)**: Activate/suppress tracing exclusively via `langsmith.tracing_context(...)` and `RunnableConfig`.
- **Secret Hygiene & Exact Monetary Math (Principle III)**: Store `LANGSMITH_API_KEY` as `SecretStr`, never log/print/expose it, preserve `src/bhookh/mcp/policy.py` untouched, and serialize `savings_inr` strictly as `str(Decimal)` (never `float`).
- **Clean Layering (Principle IV)**: `src/bhookh/observability/` MUST NOT import from `bhookh.cli` or `bhookh.web`; `ComparisonResult` (`src/bhookh/models/comparison.py`) remains free of `trace_id`; `mcp/` and `models/` remain free of LangSmith imports.

**Organization**: Tasks are grouped by user story (`US1`–`US4` in priority order from [spec.md](./spec.md)) to enable independent implementation, testing, and incremental delivery.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`) — used in user story phases only
- Every task includes exact project-relative file path(s)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Declare direct `langsmith` dependency, synchronize lockfile, and create the `bhookh.observability` package skeleton.

- [X] T001 Declare direct dependency `"langsmith>=0.14.9"` in `pyproject.toml` per `plan.md` Technical Context
- [X] T002 Synchronize environment and verify lockfile consistency via `uv lock --check` / `uv sync --extra dev` for `uv.lock`
- [X] T003 [P] Create UI-agnostic observability package skeleton (`__init__.py`, `anonymizer.py`, `tracing.py` stubs with module docstrings) in `src/bhookh/observability/__init__.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core offline test isolation, typed LangSmith configuration with fail-fast validation, privacy-by-default anonymizer, and explicit `tracing_context` core that MUST complete before ANY user story begins.

**⚠️ CRITICAL**: No user story work can begin until Phase 2 passes all unit tests. Follow strict Red–Green–Refactor (write tests first and observe them fail before implementing).

### Tests for Foundational Phase (Write First — Must Fail Before Implementation) ⚠️

- [X] T004 [P] Write unit tests for LangSmith settings defaults (tracing off, APAC endpoint, `bhookh`/`local`), case-normalized standard environments, optional `langsmith_workspace_id`, disabled-mode tolerance for invalid/leftover vars, and enabled-mode fail-fast validation (missing API key, blank/invalid agent ID, unsupported env, malformed endpoint, conflicting `LANGSMITH_PROJECT`/`LANGCHAIN_PROJECT`/`LANGCHAIN_SESSION`) in `tests/unit/test_observability_config.py`
- [X] T005 [P] Write unit tests for `create_bhookh_anonymizer()` (`max_depth=24`) and `redact_text()` covering pre-rules (greedy `AIza...`, escaped-quote JSON secrets, OAuth URL `[?&]code=...` while preserving JSON coupon `"code"`), `DEFAULT_SECRET_RULES`, and Indian PII rules (phones, emails, structured/free-text addresses, PIN codes, GPS coordinates) vs preserved non-PII domain fields in `tests/unit/test_observability_anonymizer.py`
- [X] T006 [P] Write unit tests for `build_agent_address`, `get_tracing_client` caching/config signature, `comparison_tracing_context` (`enabled=False` ambient suppression vs `enabled=True` with `langsmith.uuid7()` root `bhookh.compare` + `address=` + zero `project_name` + zero `os.environ` mutation), `flush_tracing(timeout=5.0)` fault isolation, and `reset_tracing_client` using mocked `requests.Session` in `tests/unit/test_observability_tracing.py`

### Implementation for Foundational Phase

- [X] T007 Extend `BhookhSettings` with `DEFAULT_LANGSMITH_ENDPOINT`, `DEFAULT_LANGSMITH_AGENT_ID`, `DEFAULT_LANGSMITH_AGENT_ENVIRONMENT`, all constrained fields (`data-model.md`: `BhookhSettings.langsmith_tracing`, `BhookhSettings.langsmith_api_key`, `BhookhSettings.langsmith_endpoint`, `BhookhSettings.langsmith_workspace_id`, `BhookhSettings.langsmith_agent_id`, `BhookhSettings.langsmith_agent_environment`, `BhookhSettings.langsmith_hide_inputs`, `BhookhSettings.langsmith_hide_outputs`, `BhookhSettings.langsmith_project`, `BhookhSettings.langchain_project`, `BhookhSettings.langchain_session`), disabled-mode-tolerant `_normalize_values`, and fail-fast `@model_validator(mode="after")` in `src/bhookh/config.py`
- [X] T008 [P] Implement `create_bhookh_anonymizer()` (`max_depth=24`) and `redact_text(text: str) -> str` following `data-model.md` (`AnonymizerPolicy`) and `contracts/observability-api.md` §2.1 & §4.1 in `src/bhookh/observability/anonymizer.py`
- [X] T009 Implement core `ComparisonEntrypoint`, `TracingDisabledError`, `ComparisonTraceHandle` (`data-model.md`: `ComparisonTraceHandle.trace_id`, `ComparisonTraceHandle.thread_id`, `ComparisonTraceHandle.run_config`), `build_agent_address`, `get_tracing_client` (always attaching `create_bhookh_anonymizer()`), `comparison_tracing_context` (required kw-only `settings`, `entrypoint`, `model_name`, `has_address_override`, optional `thread_id`; pre-run tags and `data-model.md`: `TraceMetadata.app`, `TraceMetadata.app_version`, `TraceMetadata.entrypoint`, `TraceMetadata.model`, `TraceMetadata.thread_id`, `TraceMetadata.has_address_override`), `flush_tracing(timeout=5.0)`, and `reset_tracing_client` in `src/bhookh/observability/tracing.py`
- [X] T010 Re-export public observability symbols in `src/bhookh/observability/__init__.py`
- [X] T011 Extend `autouse=True` test isolation fixture to delete all 17 `LANGSMITH_*`/`LANGCHAIN_*`/`HOSTED_LANGSERVE_PROJECT_NAME` env vars, clear `langsmith.utils` LRU caches (`get_tracer_project`, `get_env_var` if cached), and call `reset_tracing_client()` before and after each test in `tests/conftest.py`

**Checkpoint**: Foundation ready — `uv run pytest tests/unit/test_observability_config.py tests/unit/test_observability_anonymizer.py tests/unit/test_observability_tracing.py` passes offline with zero network calls. User story implementation can now begin.

---

## Phase 3: User Story 1 - Opt-In End-to-End Comparison Tracing Across All Entrypoints (Priority: P1) 🎯 MVP

**Goal**: Deliver opt-in end-to-end LangSmith tracing across CLI `compare`, interactive `chat`, and Web PWA `serve` with APAC default (and configurable US/EU), `bhookh` agent addressing (`local`/`production`), full nested run hierarchy, fail-fast startup validation, bounded exit/shutdown flushing, concurrent Web PWA isolation, and fault-isolated continuity during observability outages.

**Independent Test**: Run comparisons through CLI `compare`, interactive `chat`, and Web PWA `serve` with tracing disabled (zero observability calls, identical results/JSON) and with tracing enabled against a mocked `requests.Session` sink (verifying APAC default & alternate region, `lrn:agents/bhookh/environments/<env>`, nested hierarchy, bounded CLI/server flush, concurrent Web isolation, fail-fast errors on misconfiguration, and comparison continuity on LangSmith transport failure).

### Tests for User Story 1 (Write First — Must Fail Before Implementation) ⚠️

- [X] T012 [P] [US1] Update `_FakeGraph.astream` to accept `config: dict[str, Any] | None = None` and add unit tests verifying `stream_comparison` passes `handle.run_config` when tracing is enabled and produces zero tracing calls when disabled in `tests/unit/test_web_streaming.py`
- [X] T013 [P] [US1] Update `_FakeGraph.astream` to accept `config: dict[str, Any] | None = None` and verify existing SSE and `/api/status` contracts remain unchanged when tracing is disabled in `tests/contract/test_web_api.py`
- [X] T014 [P] [US1] Write offline end-to-end integration tests with mocked `requests.Session` (using full static `batch_ingest_config` per `research.md` §5 and `monkeypatch.setattr` only) covering CLI `compare` (including clean `--json` stdout), interactive `chat`, Web PWA `serve` concurrent tab isolation, APAC default & US/EU override, `bhookh` agent addressing, bounded `flush_tracing(5.0)` on exit/shutdown, fail-fast startup errors on `compare`/`chat`/`serve`, and transport outage fault isolation in `tests/integration/test_observability_e2e.py`

### Implementation for User Story 1

- [X] T015 [US1] Extend `run_comparison` with required keyword-only `entrypoint: ComparisonEntrypoint` and `thread_id: str | None` (zero `= None` dependency defaults), wrap `graph.ainvoke` in `comparison_tracing_context(..., has_address_override=bool(swiggy_address_id or zomato_address_id or address_hint_override))`, pass `config=handle.run_config`, and invoke `handle.record_outcome(result)` in `src/bhookh/agent/graph.py`
- [X] T016 [US1] Resolve `settings = get_settings()` once at `compare_command` and `chat_command` with fail-fast `ValidationError` handling (`typer.Exit(code=1)`), pass `settings`, `entrypoint`, and `thread_id` explicitly to `_execute_comparison` (removing its internal `get_settings()` call), and invoke `flush_tracing(timeout=5.0)` in `finally:` blocks (keeping stdout clean for `--json`) in `src/bhookh/cli/compare_cmd.py`
- [X] T017 [P] [US1] Catch `ValidationError` around `get_settings()` in `serve_command` so tracing misconfiguration fails fast at `bhookh serve` startup with an actionable stderr error and exit code 1 in `src/bhookh/cli/serve_cmd.py`
- [X] T018 [P] [US1] Wrap `graph.astream(initial_state, config=handle.run_config, stream_mode="updates")` in `comparison_tracing_context(settings=settings, entrypoint="web", model_name=model_name, thread_id=None, has_address_override=bool(request.addresses.swiggy or request.addresses.zomato or request.address_hint))` using already-required `settings`/`model_name` parameters and call `handle.record_outcome(final_result)` in `src/bhookh/web/streaming.py`
- [X] T019 [P] [US1] Attach a Starlette ASGI `lifespan` async context manager to `create_web_app` calling `await asyncio.to_thread(flush_tracing, timeout=5.0)` on shutdown in `src/bhookh/web/app.py`

**Checkpoint**: User Story 1 (MVP) is independently functional and verifiable across CLI `compare`, `chat`, and Web PWA `serve`.

---

## Phase 4: User Story 2 - Privacy-Safe Redaction & Secret Hygiene by Default (Priority: P1)

**Goal**: Guarantee that sensitive PII (Indian phones, emails, detailed residential addresses, PINs, GPS coordinates) and secrets (OAuth/refresh tokens, auth codes, `Bearer` headers, `AIza`/LLM/LangSmith API keys) are redacted across all trace surfaces before leaving the machine while non-PII debugging fields stay intact, support the `LANGSMITH_HIDE_INPUTS`/`LANGSMITH_HIDE_OUTPUTS` escape hatch, protect `LANGSMITH_API_KEY` from every output channel, and keep automated tests 100% offline-safe.

**Independent Test**: Pass realistic mixed PII/secret + non-PII payloads (nested MCP tool strings, error messages, metadata) through the tracing pipeline under default settings and with `LANGSMITH_HIDE_INPUTS=true LANGSMITH_HIDE_OUTPUTS=true`; verify 100% sensitive redaction, 100% non-PII preservation, zero `LANGSMITH_API_KEY` leakage in terminal/logs/Web responses/traces, and zero outbound telemetry when `uv run pytest` runs with `LANGSMITH_TRACING=true` set in the shell.

### Tests for User Story 2 (Write First — Must Fail Before Implementation) ⚠️

- [X] T020 [P] [US2] Add mixed-payload privacy matrix tests verifying simultaneous redaction of Indian phones, emails, OAuth/refresh tokens, auth codes, `Bearer` headers, API keys, escaped JSON secrets, `formatted_address`, `building_or_society`, `display_name` building suffixes, unit/street lines, PIN codes, and GPS coordinates alongside 100% preservation of `Home`/`Work` labels, restaurant names, dish names, coupon `"code"`, numeric IDs, and INR totals in `tests/unit/test_observability_anonymizer.py`
- [X] T021 [P] [US2] Add unit tests verifying `LANGSMITH_HIDE_INPUTS=true` and `LANGSMITH_HIDE_OUTPUTS=true` emit `inputs={}` and `outputs={}` while still attaching `create_bhookh_anonymizer()` to scrub `error` and `metadata` and preserving trace hierarchy, tags, and non-PII metadata in `tests/unit/test_observability_tracing.py`
- [X] T022 [P] [US2] Add end-to-end privacy, secret-hygiene, and offline test-isolation tests verifying `LANGSMITH_API_KEY` never appears in CLI stdout/stderr, `--json`, Web HTTP/SSE responses, or captured trace payloads, and verifying ambient `LANGSMITH_TRACING=true` + `.env` produces zero outbound network calls under pytest in `tests/integration/test_observability_e2e.py`

### Implementation for User Story 2

- [X] T023 [US2] Audit and harden all pre-rules, `DEFAULT_SECRET_RULES` ordering, and Indian PII patterns (including escaped-quote JSON and `display_name` `" — "` suffix scrubbing) against the mixed-payload matrix in `src/bhookh/observability/anonymizer.py` per `data-model.md` (`AnonymizerPolicy`)
- [X] T024 [US2] Audit and harden `get_tracing_client`, `comparison_tracing_context`, and diagnostic logging so `create_bhookh_anonymizer()` is always attached regardless of `langsmith_hide_inputs`/`langsmith_hide_outputs` and `langsmith_api_key` is never logged or interpolated into exception messages in `src/bhookh/observability/tracing.py`

**Checkpoint**: User Stories 1 and 2 both pass independently with zero PII/secret leakage and verified offline test isolation.

---

## Phase 5: User Story 3 - Searchable Trace Enrichment, Session Threads & Cost Visibility (Priority: P2)

**Goal**: Enrich every comparison trace with consistent operation names (including deterministic helper spans), searchable pre- and post-run tags, structured non-PII outcome metadata (label-only `address_label`, exact `str(Decimal)` `savings_inr`, per-platform statuses), grouped multi-turn `chat` threads, per-tab Web PWA session threads, and automatic LLM token/latency attribution.

**Independent Test**: Execute (a) single-shot CLI `compare`, (b) multi-turn interactive `chat` (2+ turns), and (c) multiple Web PWA comparisons in one tab and a second tab against a mocked sink; verify operation names (`bhookh.compare`, `parse_query`, `swiggy_node`, `zomato_node`, `synthesize`, `bhookh.resolve_delivery_location`, `bhookh.compute_winner_and_savings`), tags (`entrypoint:*`, `env:*`, `model:*`, `intent:*`, `platform:*`), non-PII metadata (label-only `address_label`, exact string `savings_inr`), shared `thread_id` across `chat` turns and same-tab Web requests (distinct across tabs), and LLM `usage_metadata`/latency recording.

### Tests for User Story 3 (Write First — Must Fail Before Implementation) ⚠️

- [X] T025 [P] [US3] Add unit tests for `ComparisonTraceHandle.record_outcome(result)` verifying in-memory `root_run.add_tags(...)` (`intent:*`, `platform:*`) and `root_run.add_metadata(...)` (`address_label` single & multi-platform label-only extraction never using `display_name`/`formatted_address`/`badge`, `winner`, exact `str(Decimal)` `savings_inr`, `swiggy_status`, `zomato_status`, `clarification_needed`, `order_attempt` short-circuit, and fault isolation on SDK error) in `tests/unit/test_observability_tracing.py`
- [X] T026 [P] [US3] Add unit tests for `CompareRequest.session_id` validation (trimming, blank→`None`, `max_length=128`) and `stream_comparison` forwarding `request.session_id` as `thread_id` (falling back to fresh `uuid7` when omitted) in `tests/unit/test_web_streaming.py`
- [X] T027 [P] [US3] Add integration tests verifying operation names (`bhookh.compare`, stage nodes, `bhookh.resolve_delivery_location`, `bhookh.compute_winner_and_savings`), complete tags and non-PII outcome metadata, multi-turn `chat` shared `thread_id`, Web PWA same-tab vs cross-tab `session_id` thread isolation, and LLM `usage_metadata`/latency capture in `tests/integration/test_observability_e2e.py`

### Implementation for User Story 3

- [X] T028 [US3] Implement full `ComparisonTraceHandle.record_outcome(result: ComparisonResult)` mutating the active outer `RunTree` in-memory (`root_run.add_tags(...)`, `root_run.add_metadata(...)`) with post-run tags and constrained outcome fields (`data-model.md`: `TraceMetadata.address_label`, `TraceMetadata.query_intent`, `TraceMetadata.winner`, `TraceMetadata.savings_inr`, `TraceMetadata.swiggy_status`, `TraceMetadata.zomato_status`, `TraceMetadata.clarification_needed`) in `src/bhookh/observability/tracing.py`
- [X] T029 [P] [US3] Wrap delivery address resolution and winner/savings calculation calls in `langsmith.trace("bhookh.resolve_delivery_location", run_type="chain")` and `langsmith.trace("bhookh.compute_winner_and_savings", run_type="chain")` (keeping `src/bhookh/mcp/addresses.py` and `src/bhookh/models/comparison.py` LangSmith-free) in `src/bhookh/agent/nodes.py`
- [X] T030 [P] [US3] Generate one session `thread_id = str(langsmith.uuid7())` at `chat_command` startup and reuse it across all turns and clarification follow-ups in `src/bhookh/cli/compare_cmd.py`
- [X] T031 [P] [US3] Add `session_id` field (`data-model.md`: `CompareRequest.session_id`) with trimming/blank-to-`None` normalization to `CompareRequest` in `src/bhookh/web/models.py`
- [X] T032 [US3] Forward `thread_id=request.session_id` into `comparison_tracing_context(...)` in `src/bhookh/web/streaming.py` (depends on T031)
- [X] T033 [P] [US3] Persist per-tab `bhookh_tab_session_id` in `sessionStorage` (`crypto.randomUUID()` with safe in-memory fallback) and include `session_id` in `POST /api/compare` payloads in `src/bhookh/web/static/app.js`

**Checkpoint**: User Stories 1, 2, and 3 all pass independently with full trace taxonomy, non-PII outcome metadata, session threads, and token/latency attribution.

---

## Phase 6: User Story 4 - Web PWA Comparison Result Feedback Linked to Traces (Priority: P3)

**Goal**: Enable Web PWA users to submit quick thumbs up/down feedback (with an optional redacted comment ≤500 chars) linked directly to the exact comparison trace via SSE `trace_id` and `POST /api/feedback`, with clean UI hiding and `503` rejection when tracing is disabled and non-blocking error handling when LangSmith is unavailable.

**Independent Test**: Run a Web PWA comparison with tracing enabled (verifying `trace_id` on terminal SSE `result` frame only, never on `progress`/`error` or `ComparisonResult`); submit thumbs up/down with and without comments via `POST /api/feedback` (verifying `200` + `FeedbackResponse`, comment PII redaction, `address=` passed to `create_feedback`, `422` validation errors, `502` sanitized upstream error, and `lifespan` flush); repeat with tracing disabled (verifying `trace_id=None`, `#feedback-bar` hidden, and `POST /api/feedback` returning `503`).

### Tests for User Story 4 (Write First — Must Fail Before Implementation) ⚠️

- [X] T034 [P] [US4] Add unit tests for `record_user_feedback` verifying `TracingDisabledError` when tracing is off, `redact_text(comment)` scrubbing before export, and `client.create_feedback(key="user_rating", score=..., comment=..., trace_id=..., address=...)` invocation in `tests/unit/test_observability_tracing.py`
- [X] T035 [P] [US4] Add unit tests verifying `CompareProgressEvent.trace_id` is populated only on terminal `event == "result"` when tracing is enabled, remains `None` on `progress`/`error` frames and when tracing is disabled, and is absent from `ComparisonResult` in `tests/unit/test_web_streaming.py`
- [X] T036 [P] [US4] Write contract tests for `POST /api/feedback` covering `200 OK` (`FeedbackResponse`), `422` (malformed JSON, non-UUID `trace_id`, out-of-range/boolean `score`, `comment` > 500 chars), `503` when tracing disabled, `502` sanitized error on upstream failure, `Cache-Control: no-store`, comment PII redaction, `address=` wire forwarding, and ASGI `lifespan` flush on shutdown in `tests/contract/test_web_feedback_api.py`

### Implementation for User Story 4

- [X] T037 [P] [US4] Add `trace_id` (`data-model.md`: `CompareProgressEvent.trace_id`) to `CompareProgressEvent`, plus `FeedbackRequest` (`data-model.md`: `FeedbackRequest.trace_id`, `FeedbackRequest.score`, `FeedbackRequest.comment`) and `FeedbackResponse` (`data-model.md`: `FeedbackResponse.status`, `FeedbackResponse.feedback_id`) in `src/bhookh/web/models.py`
- [X] T038 [P] [US4] Implement `record_user_feedback(settings, *, trace_id, score, comment=None) -> str` (raising `TracingDisabledError` when disabled, scrubbing `comment` via `redact_text`, calling `client.create_feedback(..., key="user_rating", trace_id=trace_id, address=build_agent_address(settings))`) in `src/bhookh/observability/tracing.py` and export it in `src/bhookh/observability/__init__.py`
- [X] T039 [US4] Emit `trace_id=handle.trace_id` on the terminal `event == "result"` frame only (leaving `progress`/`error` frames and disabled runs at `None`) in `src/bhookh/web/streaming.py` (depends on T037)
- [X] T040 [US4] Register `Route("/api/feedback", submit_feedback, methods=["POST"])` using injected `settings` on `create_web_app`, validating `FeedbackRequest`, returning `503` when disabled, offloading `record_user_feedback` via `asyncio.to_thread`, and returning `200` (`FeedbackResponse`) or sanitized `502` on upstream error in `src/bhookh/web/app.py` (depends on T037, T038)
- [X] T041 [P] [US4] Add hidden-by-default accessible `#feedback-bar` markup directly above `#disclaimer-box` (thumbs up/down buttons, optional `maxlength="500"` comment input, submit button, status region) in `src/bhookh/web/static/index.html`
- [X] T042 [P] [US4] Add compact accessible `#feedback-bar` styles supporting both light and dark themes in `src/bhookh/web/static/styles.css`
- [X] T043 [US4] Implement Web PWA feedback UI state machine (`hidden`/`idle`/`submitting`/`submitted`/`error`), `state.lastTraceId` / `state.feedbackSubmittedFor` tracking, duplicate-submit lock, new-search reset, `POST /api/feedback` call, and non-blocking error notice preserving results in `src/bhookh/web/static/app.js` (depends on T033, T041)
- [X] T044 [P] [US4] Bump service worker `CACHE_NAME` from `"bhookh-shell-v5"` to `"bhookh-shell-v6"` in `src/bhookh/web/static/sw.js`

**Checkpoint**: All four user stories (US1–US4) are independently functional and tested.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Operational documentation, offline quickstart validation, and full Constitution v1.1.0 quality-gate verification.

- [X] T045 [P] Document commented LangSmith configuration variables (APAC default, US/EU examples, `bhookh` agent + `local`/`production`, optional `LANGSMITH_WORKSPACE_ID`, `LANGSMITH_HIDE_INPUTS`/`LANGSMITH_HIDE_OUTPUTS`, and legacy project-var conflict rule) in `.env.example`
- [X] T046 [P] Add Observability (LangSmith) setup section covering one-time LangSmith UI agent creation, APAC/US/EU regions, `local`/`production` environments, legacy project conflict rule, privacy redaction vs `LANGSMITH_HIDE_OUTPUTS` token/cost tradeoff, and Web PWA feedback in `README.md`
- [X] T047 Run offline validation checks from `specs/014-langsmith-observability/quickstart.md` §2–§3 (all 5 CLI fail-fast misconfiguration commands plus `LANGSMITH_TRACING=true LANGSMITH_API_KEY=lsv2_pt_dummy LANGSMITH_PROJECT=legacy uv run pytest`)
- [X] T048 Run all five mandatory Constitution quality gates (`uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`) across `src/` and `tests/` and resolve any reported issues

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS all user stories (US1–US4)**.
- **Phase 3 (US1 — P1 MVP)**: Depends on Phase 2.
- **Phase 4 (US2 — P1)**: Depends on Phase 2 (and benefits from US1 entrypoints for end-to-end secret-hygiene checks in `tests/integration/test_observability_e2e.py`).
- **Phase 5 (US3 — P2)**: Depends on Phase 2 and US1 entrypoint wiring (`graph.py`, `compare_cmd.py`, `streaming.py`).
- **Phase 6 (US4 — P3)**: Depends on Phase 2 and US1/US3 web wiring (`models.py`, `streaming.py`, `app.py`, `app.js`).
- **Phase 7 (Polish)**: Depends on all desired user stories (US1–US4) being complete.

### Within Each Phase (Strict TDD Order)

1. Write test tasks first and observe them FAIL (Red).
2. Implement models/core modules before services/routes/UI (Green).
3. Refactor while keeping all tests green and static checks clean.

### Parallel Opportunities

- **Phase 2**: T004, T005, T006 (unit test suites) can run in parallel; T007 and T008 (`config.py` and `anonymizer.py`) can run in parallel.
- **Phase 3 (US1)**: T012, T013, T014 (test tasks) can run in parallel; T017, T018, T019 (`serve_cmd.py`, `streaming.py`, `app.py`) can run in parallel after T015/T016.
- **Phase 4 (US2)**: T020, T021, T022 (privacy/escape-hatch/isolation tests) can run in parallel.
- **Phase 5 (US3)**: T025, T026, T027 (tests) can run in parallel; T029, T030, T031, T033 (`nodes.py`, `compare_cmd.py`, `web/models.py`, `app.js`) can run in parallel.
- **Phase 6 (US4)**: T034, T035, T036 (tests) can run in parallel; T037, T038, T041, T042, T044 (`web/models.py`, `tracing.py`, `index.html`, `styles.css`, `sw.js`) can run in parallel.
- **Phase 7 (Polish)**: T045 and T046 (`.env.example` and `README.md`) can run in parallel before T047–T048.

---

## Parallel Example: User Story 4

```text
# Write all US4 tests in parallel first (Red):
T034 [P] [US4] tests/unit/test_observability_tracing.py
T035 [P] [US4] tests/unit/test_web_streaming.py
T036 [P] [US4] tests/contract/test_web_feedback_api.py

# Implement disjoint backend + static UI files in parallel (Green):
T037 [P] [US4] src/bhookh/web/models.py
T038 [P] [US4] src/bhookh/observability/tracing.py & __init__.py
T041 [P] [US4] src/bhookh/web/static/index.html
T042 [P] [US4] src/bhookh/web/static/styles.css
T044 [P] [US4] src/bhookh/web/static/sw.js
```

---

## Implementation Strategy

### MVP First (Phases 1–3 + Phase 4 P1 Safety)

1. Complete **Phase 1 (Setup)** + **Phase 2 (Foundational)** — offline isolation, fail-fast config, anonymizer, and core `tracing_context`.
2. Complete **Phase 3 (US1 — P1)** — opt-in end-to-end tracing across CLI `compare`, `chat`, and Web PWA `serve` with bounded exit flushing.
3. Complete **Phase 4 (US2 — P1)** — verified default PII/secret redaction, `hide_inputs`/`hide_outputs` escape hatch, and secret hygiene across all surfaces.
4. **STOP & VALIDATE**: Run offline tests and fail-fast CLI checks before expanding to P2/P3.

### Incremental Delivery

1. **MVP (US1 + US2)**: Safe, privacy-redacted, opt-in end-to-end tracing across all entrypoints.
2. **Increment 2 (US3 — P2)**: Helper spans, rich post-run tags & non-PII metadata, `chat` & per-tab Web threads, and token/cost visibility.
3. **Increment 3 (US4 — P3)**: SSE `trace_id`, `POST /api/feedback`, and conditional Web PWA thumbs up/down UI.
4. **Final (Phase 7)**: `.env.example`, `README.md`, quickstart checks, and all 5 Constitution quality gates.
