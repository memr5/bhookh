# Technical Research & Offline SDK Verification: LangSmith Observability (`014-langsmith-observability`)

**Date**: 2026-12-23
**Worktree Branch**: `014-langsmith-observability`
**Verified Stack Versions** (from worktree `.venv`):
- `langchain==1.7.0`
- `langchain-core==1.9.5`
- `langgraph==1.3.4`
- `langsmith==0.18.0`
- `langchain-google-genai==4.6.0`
- `uuid-utils==1.3.0`
- `pydantic==2.14.4` / `pydantic-settings==2.16.4`
- `starlette==1.10.0`

All SDK spikes in this document were executed **100% offline** in the isolated worktree via `uv run python` with a mocked `requests.Session` that fails on any unexpected HTTP call and captures serialized wire payloads.

---

## 1. Explicit Tracing Without `os.environ` Mutation (Critical Spike)

### Decision

1. **Use `langsmith.tracing_context(...)` with an explicit `langsmith.Client` and `langsmith.agent_address(...)`** as the sole tracing activation mechanism across CLI `compare`, CLI `chat`, and Web PWA `serve` — with **zero `os.environ` mutation**.
2. **Generate root `run_id` via `langsmith.uuid7()`** (which returns a stdlib `uuid.UUID`) and wrap comparison execution in an outer `ls.trace("bhookh.compare", run_type="chain", run_id=root_run_id, client=client)` nested inside `ls.tracing_context(...)`. Pass `run_config = {"metadata": {"thread_id": resolved_thread_id}}` into LangGraph (so LangGraph nests cleanly under `bhookh.compare` with uniform `trace_id == root_run_id` and no `run_id` collision), and let `ComparisonTraceHandle.record_outcome(result)` enrich the root run in-memory via `root_run.add_tags(...)` and `root_run.add_metadata(...)` before `ls.trace` exits (emitting a single non-blocking background multipart patch with `dotted_order` and `address`).
3. **Explicitly suppress ambient tracing** with `ls.tracing_context(enabled=False)` when `settings.langsmith_tracing` is `False`, preventing stray `LANGSMITH_TRACING=true` / `LANGCHAIN_TRACING_V2=true` shell variables from silently exporting traces.
4. **Declare `langsmith>=0.14.9` directly in `pyproject.toml` `dependencies`** (already locked at `0.18.0` in `uv.lock`; no new third-party package is introduced).

### Spike Evidence (Pinned Versions)

Offline verification against `langchain 1.7.0`, `langchain-core 1.9.5`, `langgraph 1.3.4`, and `langsmith 0.18.0` with all `LANGSMITH_*` and `LANGCHAIN_*` environment variables unset (`env -u ...`) confirmed:

| Probe Scenario | Observed Wire Result (Mocked `requests.Session`) |
|---|---|
| `ls.tracing_context(enabled=True, client=custom_client, address=ls.agent_address("bhookh", "local"), tags=..., metadata=...)` wrapping `graph.ainvoke(..., config={"run_id": root_id, "run_name": "bhookh.compare", "metadata": {"thread_id": tid}})` with nested `create_agent()` + tool calls | **9 `POST /runs` + 9 `PATCH`** sent to `https://apac.api.smith.langchain.com/runs`. Every run (root `bhookh.compare`, graph node, nested `create_agent` `LangGraph`, `model`, LLM, `tools`, tool) had `address="lrn:agents/bhookh/environments/local"`, `session_name=None`, uniform `trace_id == str(root_id)`, and `extra.metadata.thread_id == tid`. |
| `ls.tracing_context(...)` wrapping `async for chunk in graph.astream(..., stream_mode="updates", config=...)` | **9 `POST /runs`** emitted identically with uniform `trace_id == str(root_id)`, APAC endpoint, `address="lrn:agents/bhookh/environments/local"`, and propagated `thread_id`. |
| Parallel fan-out `StateGraph` (`START -> [node_a, node_b] -> END`, each invoking a nested `create_agent()`) | All 9 runs across both parallel branches shared the single `trace_id == str(root_id)`, `address="lrn:agents/bhookh/environments/local"`, `session_name=None`, and `thread_id`. |
| Async generator yielding inside `with ls.tracing_context(...)` closed from a **different** `asyncio.Task` (simulating SSE client disconnect in Starlette) | Completed cleanly with **no `ValueError` on `ContextVar.reset`**. |
| `LANGSMITH_TRACING=true` in `os.environ` wrapped in `with ls.tracing_context(enabled=False):` | Zero runs emitted; zero network calls attempted. |
| Raw `uuid_utils.uuid7()` passed directly in `config["run_id"]` | **FAILED** — `isinstance(uuid_utils.uuid7(), uuid.UUID)` is `False`. Pydantic v2 inside `RunTree` rejected it (`type=uuid_type`), silently dropping the root run and breaking parent-child indexing (`TracerException: No indexed run ID ...`). |
| **`langsmith.uuid7()`** passed in `config["run_id"]` or `ls.trace(..., run_id=root_id)` | **PASSED** — `langsmith.uuid7()` returns stdlib `<class 'uuid.UUID'>` (`isinstance(..., uuid.UUID) == True`) with UUIDv7 time ordering, accepted directly by `RunTree`, `ls.trace`, and `RunnableConfig`. |
| Outer `ls.trace("bhookh.compare", run_type="chain", run_id=root_id, client=client)` nested inside `ls.tracing_context(...)` + `root_run.add_tags(...)` / `root_run.add_metadata(...)` before exit | **PASSED** — All 6 runs (root `bhookh.compare` + nested LangGraph + `create_agent` + LLM) shared uniform `trace_id == str(root_id)` and `address="lrn:agents/bhookh/environments/local"`; root PATCH carried merged pre- and post-run tags (`['entrypoint:web', 'env:local', 'intent:specific_dish', 'platform:swiggy']`), outcome metadata (`winner`, `savings_inr`), and `dotted_order` (avoiding synchronous `PATCH /runs/{id}` races that occur when calling `client.update_run` without `dotted_order`). |

#### How `langchain-core 1.9.5` Resolves `tracing_context` Internally

Inspection of `langchain_core.callbacks.manager._configure` and `langchain_core.tracers.context` confirmed the exact wiring:
1. `_tracing_v2_is_enabled()` calls `langsmith.utils.tracing_is_enabled()`, which checks `get_tracing_context()["enabled"]` **first** (before environment variables).
2. When enabled and no `LangChainTracer` is already attached, `_configure` instantiates `LangChainTracer(**_get_tracer_kwargs())`, where `_get_tracer_kwargs()` forwards `project_name`, `address`, `client`, `tags`, and `metadata` from `langsmith.run_helpers.get_tracing_context()`.
3. `LangChainTracer.__init__` natively accepts `address: AgentAddress | None = None` and `client: Client | None = None`.

#### Agent Addressing vs. Legacy `LANGSMITH_PROJECT` Conflict Verification

Inspection of `langsmith._internal._addressing` and live offline probes confirmed the 5-tier destination precedence:
1. `tracing_context` (highest)
2. `langsmith_extra`
3. `@traceable` / `trace` arguments
4. `configure`
5. Environment variables (`LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, `LANGCHAIN_SESSION`, `LANGSMITH_AGENT_*`)

Probe results:
- Setting `LANGSMITH_PROJECT=legacy-proj`, `LANGCHAIN_PROJECT=legacy-proj`, or `LANGCHAIN_SESSION=legacy-proj` in `os.environ` while calling `ls.tracing_context(enabled=True, client=c, address=ls.agent_address("bhookh", "local"))` produced **zero conflict and zero warnings**: level-1 `address` cleanly won, emitting `address="lrn:agents/bhookh/environments/local"` and `session_name=None` on every run.
- Passing **both** `project_name=...` and `address=...` at the same level raised `LangSmithUserError: A run is addressed by project (...) or by address (...), not both.`
- Therefore, `bhookh` MUST **never** pass `project_name` to `tracing_context` or `LangChainTracer`, and MUST always address runs exclusively via `ls.agent_address(settings.langsmith_agent_id, settings.langsmith_agent_environment)`.

#### Existing Test-Double Compatibility Note (`stream_comparison`)

Inspection of `tests/contract/test_web_api.py` (`_FakeGraph.astream`, L56) and `tests/unit/test_web_streaming.py` (`_FakeGraph.astream`, L67) revealed that existing `_FakeGraph` test doubles currently define:
```python
async def astream(self, state: dict[str, Any], *, stream_mode: str = "updates") -> AsyncIterator[dict[str, Any]]:
```
They do **not** yet accept a `config` parameter (and both tests patch `bhookh.web.streaming.build_comparator_graph` via `monkeypatch.setattr` per Constitution v1.1.0 Principle V — zero test-only DI hooks). When `stream_comparison` passes `config=handle.run_config` to `graph.astream(...)`:
- Update `_FakeGraph.astream` in both test files to accept `config: dict[str, Any] | None = None` (matching LangGraph's real `CompiledStateGraph.astream(input, config=..., stream_mode=...)` signature), and always pass `config=handle.run_config`.

### Rationale

`ls.tracing_context(...)` is the single idiomatic LangSmith primitive that:
- Never mutates process-global `os.environ` (Constitution Principle II: Explicit Over Implicit; safe for concurrent requests and tests).
- Propagates `client`, `address`, `tags`, and `metadata` automatically into LangGraph root runs, parallel fan-out nodes (`swiggy_node`, `zomato_node`), nested `create_agent()` subgraphs, LLM/tool child spans, **and** any future `@traceable` helpers.
- Suppresses ambient shell tracing deterministically via `enabled=False` when `bhookh` tracing is off.

### Alternatives Considered

- **Mutating `os.environ["LANGSMITH_TRACING"] = "true"` at startup**: Rejected. Violates Constitution Principle II, leaks state across pytest cases and concurrent contexts, and triggers `warn_on_env()` conflicts if a developer already has `LANGSMITH_PROJECT` set in their shell.
- **Passing `LangChainTracer(client=..., address=...)` only in `config["callbacks"]`**: Tested and confirmed working for pure LangGraph/LangChain runs (5/5 runs traced with APAC URL, `address`, `tags`, and `thread_id`). However, callbacks alone do **not** propagate to `@traceable` functions and do **not** suppress ambient `LANGSMITH_TRACING=true` when `bhookh` tracing is disabled. Using `ls.tracing_context(...)` covers both LangGraph and `@traceable` with one uniform primitive.
- **`langchain_core.tracers.context.tracing_v2_enabled(client=..., address=...)`**: Does not accept `metadata` or `enabled=False`, and does not cover `@traceable`. Superseded by `ls.tracing_context`.

---

## 2. Configuration & Fail-Fast Rules (`src/bhookh/config.py`)

### Decision

Extend `BhookhSettings` (frozen `pydantic_settings.BaseSettings` in `src/bhookh/config.py`) with minimal, explicitly typed LangSmith fields aligned 1:1 with LangSmith's official environment variable names (no prefix fallback chains, honoring Constitution Principles I & II):

```python
DEFAULT_LANGSMITH_ENDPOINT = "https://apac.api.smith.langchain.com"
DEFAULT_LANGSMITH_AGENT_ID = "bhookh"
DEFAULT_LANGSMITH_AGENT_ENVIRONMENT: Literal["local", "development", "staging", "production"] = "local"
```

| Field on `BhookhSettings` | Env Var | Type | Default | Notes |
|---|---|---|---|---|
| `langsmith_tracing` | `LANGSMITH_TRACING` | `bool` | `False` | Master opt-in switch; tracing is strictly off by default. |
| `langsmith_api_key` | `LANGSMITH_API_KEY` | `SecretStr \| None` | `None` | Masked in `repr`/`str`; never logged or printed (Constitution III). |
| `langsmith_endpoint` | `LANGSMITH_ENDPOINT` | `str` | `"https://apac.api.smith.langchain.com"` | APAC default per Q1; configurable for US/EU/self-hosted. |
| `langsmith_workspace_id` | `LANGSMITH_WORKSPACE_ID` | `str \| None` | `None` | Optional workspace UUID for org-scoped API keys (`FR-004`), forwarded to `Client(workspace_id=...)` when set. |
| `langsmith_agent_id` | `LANGSMITH_AGENT_ID` | `str` | `"bhookh"` | Agent Addressing ID per Q5 (validated via `ls.agent_address` when tracing is enabled). |
| `langsmith_agent_environment` | `LANGSMITH_AGENT_ENVIRONMENT` | `Literal["local", "development", "staging", "production"]` | `"local"` | Allowed LangSmith Agent Addressing environments (`FR-004`), with `local` and `production` documented as primary operational environments per Q5 (case-normalized in validator). |
| `langsmith_hide_inputs` | `LANGSMITH_HIDE_INPUTS` | `bool` | `False` | Opt-in privacy escape hatch (Q2); default `False` uses regex anonymizer. |
| `langsmith_hide_outputs` | `LANGSMITH_HIDE_OUTPUTS` | `bool` | `False` | Opt-in privacy escape hatch (Q2); default `False` uses regex anonymizer. |
| `langsmith_project` *(excluded)* | `LANGSMITH_PROJECT` | `str \| None` | `None` | `Field(default=None, exclude=True)` — legacy conflict detector (`FR-005`). |
| `langchain_project` *(excluded)* | `LANGCHAIN_PROJECT` | `str \| None` | `None` | `Field(default=None, exclude=True)` — legacy conflict detector (`FR-005`). |
| `langchain_session` *(excluded)* | `LANGCHAIN_SESSION` | `str \| None` | `None` | `Field(default=None, exclude=True)` — legacy conflict detector (`FR-005`). |

#### Fail-Fast Validation Rules (`_normalize_values` + `@model_validator(mode="after")` on `BhookhSettings`)

1. **Disabled-mode tolerance (`Spec Edge Case 1`) in `_normalize_values` (`mode="before"`)**:
   - Always normalize `langsmith_agent_environment` by stripping whitespace and calling `.lower()`.
   - When `langsmith_tracing` is falsy/unset (default `False`), drop or ignore invalid/blank `langsmith_*` overrides (such as leftover `LANGSMITH_AGENT_ENVIRONMENT=invalid`, blank `LANGSMITH_AGENT_ID`, malformed `LANGSMITH_ENDPOINT`, or legacy project vars) so `BhookhSettings()` never fails startup when tracing is disabled.
   - When `langsmith_tracing` is truthy, preserve an explicit blank `langsmith_agent_id=""` (instead of dropping it to the default `"bhookh"`) so `FR-005` fails fast on an explicitly cleared agent identifier.
2. **Validate `langsmith_endpoint` (only when `langsmith_tracing=True`)**: strip trailing `/` and require a valid `http://` or `https://` URL (via `HttpUrl` validation); fail fast with an actionable `ValidationError` on malformed URLs.
3. **Validate `langsmith_agent_id` + `langsmith_agent_environment` via `langsmith.agent_address(...)` (only when `langsmith_tracing=True`)**: fail fast at config load time on empty or invalid DNS-label agent IDs (uppercase, spaces, underscores, >63 chars) or invalid environments.
4. **Fail fast when `langsmith_tracing=True` and `langsmith_api_key is None`**: raise `ValueError("LANGSMITH_API_KEY is required when LANGSMITH_TRACING=true.")` immediately at settings construction time (Constitution Principle II).
5. **Fail fast on conflicting legacy project vars when `langsmith_tracing=True` (`FR-005`)**: if any of `langsmith_project`, `langchain_project`, or `langchain_session` (`LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, `LANGCHAIN_SESSION`) is non-empty while `langsmith_tracing=True`, raise an actionable `ValueError` instructing the operator to unset legacy project variables because `bhookh` uses Agent Addressing exclusively. (While LangSmith's SDK tier-1 `address` would override tier-5 env vars on the wire, explicit fail-fast rejection enforces `FR-005` and Constitution Principle II so conflicting configuration never goes unnoticed.) When `langsmith_tracing=False`, legacy project vars are ignored cleanly.

### Rationale

- Matches existing `BhookhSettings` conventions (`SecretStr`, `model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)`, whitespace stripping in `_normalize_values`).
- Aligns env var names (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT`, `LANGSMITH_WORKSPACE_ID`, `LANGSMITH_AGENT_ID`, `LANGSMITH_AGENT_ENVIRONMENT`, `LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS`) with standard LangSmith naming so `.env` configuration is intuitive without inventing proprietary `BHOOKH_LANGSMITH_*` aliases.
- Enforces fail-fast boundaries: misconfigured tracing fails immediately with an actionable message instead of silently dropping traces or failing on a background thread.

### Alternatives Considered

- **Supporting `LANGCHAIN_API_KEY` / `LANGCHAIN_TRACING_V2` fallback aliases**: Rejected per Constitution Principle I & II (no multi-tier fallback chains; Single Source of Truth).
- **Adding `langsmith_sampling_rate` / custom batch-size tuning knobs**: Rejected under YAGNI (Constitution Principle I); `langsmith_workspace_id` IS included per `FR-004` for org-scoped API keys, while sampling/batching knobs are omitted until required.
- **Lazy validation when the first comparison runs**: Rejected; failing fast when `BhookhSettings()` is validated surfaces misconfiguration immediately at CLI/server startup.

---

## 3. Regex Anonymizer & Secret/PII Hygiene

### Decision

1. **Build a single deterministic anonymizer in `src/bhookh/observability/anonymizer.py`** using `langsmith.anonymizer.create_anonymizer(rules, max_depth=24)` combining:
   - Pre-rules (fixing two edge cases discovered in `langsmith 0.18.0`'s `DEFAULT_SECRET_RULES`),
   - LangSmith's built-in `DEFAULT_SECRET_RULES` (Anthropic, OpenAI, LangSmith, GitHub, AWS, Google, JWT, PEM, `Authorization`/`x-api-key` headers, `Bearer`, URL credentials, contextual `KEY=value`), and
   - `bhookh`-specific PII rules (Indian phones, emails, structured & free-text street addresses, Indian PIN codes, exact GPS coordinates).
2. **Always attach `anonymizer=create_bhookh_anonymizer()` to `langsmith.Client(...)` — even when `hide_inputs=True` and/or `hide_outputs=True`**.
3. **Also scrub Web PWA feedback `comment` text** through the same redaction rules before calling `client.create_feedback(...)` (because `create_feedback` does **not** run `client._anonymizer`).

### Spike Evidence (`langsmith 0.18.0` Internals + Redaction Probes)

Inspection of `langsmith.client.Client` and `langsmith.anonymizer` plus live offline probes established:

1. **`create_anonymizer` signature & behavior**:
   - `create_anonymizer(replacer: ReplacerType, *, max_depth: Optional[int] = None) -> Callable[[Any], Any]`
   - Walks `dict`, `defaultdict`, and `list` breadth-first via `collections.deque` up to `max_depth` (default `10`; `create_secret_anonymizer` uses `24` because LangGraph/LangChain traces nest deeply, e.g. `messages[].content[].args`). We MUST use **`max_depth=24`**.
   - Does **not** parse JSON-encoded strings into nested dicts; instead, it runs every regex against every `str` leaf — including JSON-encoded strings inside `ToolMessage.content` and `build_compact_user_payload(...)`.
   - `Client._hide_run_inputs`, `_hide_run_outputs`, and `_hide_run_metadata` first clone payloads via `json.loads(_dumps_json(...))`, so `create_anonymizer`'s in-place leaf mutation **never mutates live application objects**.
2. **All 4 run surfaces scrubbed by `Client._anonymizer`**:
   - `_hide_run_inputs`: if `hide_inputs is True` returns `{}`; else runs `self._anonymizer`.
   - `_hide_run_outputs`: if `hide_outputs is True` returns `{}`; else runs `self._anonymizer`.
   - `_hide_run_error`: **always** wraps error string in `{"error": error}` and runs `self._anonymizer` (even when `hide_inputs=True, hide_outputs=True`!).
   - `_hide_run_metadata`: runs `self._anonymizer` on run metadata (unless `hide_metadata=True`).
3. **Two subtle defects caught by our offline spike in `DEFAULT_SECRET_RULES`**:
   - **Defect A — Escaped quotes in nested JSON strings**: When MCP tool payloads serialize JSON inside a JSON string (`{\"refresh_token\": \"rt_secret...\"}`), `DEFAULT_SECRET_RULES`'s contextual rule only checks `["']?` (not `\\*["']?`), so `refresh_token` leaked! **Fix**: add an escaped-quote-aware secret key/value rule.
   - **Defect B — `AIza` fixed 35-char suffix**: `DEFAULT_SECRET_RULES` uses `AIza[0-9A-Za-z_-]{35}`, which leaves trailing characters if a synthetic/extended `AIza...` key exceeds 39 chars. **Fix**: place `re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")` **before** `DEFAULT_SECRET_RULES` so the entire token is replaced in one pass.
4. **`hide_outputs=True` cost-tracking tradeoff (verified in Spike 4B Test C)**:
   - Setting `hide_inputs=True, hide_outputs=True` alongside `anonymizer=...` succeeded with zero errors: `inputs={}`, `outputs={}`, while `error` (`Authorization: Bearer ...`) and `metadata` (`email ...`) were still redacted.
   - **Important tradeoff**: `hide_outputs=True` strips `outputs.generations[0][0].message.kwargs.usage_metadata`, so LangSmith cannot compute token counts or USD cost when `LANGSMITH_HIDE_OUTPUTS=true`. This is expected for the opt-in full-hide escape hatch and will be documented in `quickstart.md`.

### Redaction Rules & Non-PII Preservation Matrix

| Category | Pattern Scope | Replacement | Preserves Non-PII? |
|---|---|---|---|
| **API Keys & Tokens** | `DEFAULT_SECRET_RULES` + pre-rule `\bAIza[0-9A-Za-z_-]{30,}\b` + escaped-quote OAuth/secret JSON fields (`access_token`, `refresh_token`, `client_secret`, `authorization_code`, `auth_code`, `api_key`, `auth_token`, `password`, `Authorization: Bearer ...`, JWT `eyJ...`) + OAuth redirect URL query param `[?&]code=...` | `[SECRET_DETECTED]` | Preserves `token_usage`, `input_tokens`, `output_tokens` (negative lookahead `(?![A-Za-z0-9])`) and explicitly preserves bare JSON `"code"` so `CouponApplied.code` (e.g. `"FLAT150"`) is never redacted (`FR-015`). |
| **Email Addresses** | `\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b` | `[EMAIL_REDACTED]` | Preserves all restaurant/dish text and URLs without `@`. |
| **Indian Phone Numbers** | (a) `+91` / `0`-prefixed 10-digit `[6-9]...` with optional space/hyphen; (b) formatted 5+5 `[6-9]\d{4}[\s-]\d{5}`; (c) contextual `phone\|mobile\|contact\|tel\|whatsapp\|call` + 10-digit `[6-9]\d{9}` (supports escaped quotes) | `[PHONE_REDACTED]` | Does **not** corrupt bare 10-digit Swiggy/Zomato `menu_item_id` or `restaurant_id` values (`"9876543210"`). |
| **Structured Address Fields** | JSON keys `formatted_address`, `building_or_society`, `addressLine`, `address_line`, `fullAddress`, `location_name`, `street_address`, `delivery_address`, `house_no`, `flat_no`, `door_no` (plain and `\"`-escaped JSON), plus compound `"display_name"` suffixes after `" — "` | `[ADDRESS_REDACTED]` | Preserves short non-PII labels (`"Home"`, `"Work"`, `"Other"`) per `FR-014`/`FR-015`; building/society names and badges are never placed into trace `address_label` metadata. |
| **Free-Text Unit / House Details** | `\b(?:flat\|apt\|apartment\|house\|h\.?\s*no\.?\|door(?:\s*no\.?)?\|plot\|unit\|room\|suite\|wing\|block\|tower)\s*(?:no\.?\|#\|:\|-)?\s*[A-Za-z]?-?\d+[A-Za-z0-9/-]*\b` | `[ADDRESS_UNIT_REDACTED]` | **Requires a digit**, so `"House of Biryani"`, `"Flat White Cafe"`, `"Roomali Roti"`, `"Plot Twist Burger"` remain 100% intact. |
| **Free-Text Street / Floor / Sector** | `\b\d+(?:st\|nd\|rd\|th)?\s+(?:floor\|flr\|main\|cross\|phase\|sector\|block\|stage\|lane\|road\|rd\|street\|st\|avenue\|ave)\b` | `[ADDRESS_STREET_REDACTED]` | Preserves `"25-30 mins"`, `"2x Biryani"`, `"500ml"`. |
| **Indian 6-Digit PIN Codes** | `(?:(?<=\bPIN[\s:-])\|(?<=,\s)\|(?<=-\s)\|(?<=\s))[1-8]\d{5}\b(?!\.\d)` | `[PIN_REDACTED]` | Preserves bare JSON `"restaurant_id": "426730"` and INR prices (`₹365.50`, `₹1,245.00`). |
| **GPS Coordinates** | JSON/KV keys `lat\|lng\|lon\|latitude\|longitude` with decimal `>= 3` fractional digits | `[COORD_REDACTED]` | Preserves `rating: 4.5`, `distance_km: 2.3`, and 2-decimal INR amounts. |

All positive leak assertions (`0` leaks) and negative domain-integrity assertions (`address_label`, `restaurants`, `dishes`, `prices`, `ids` 100% intact) passed in Spike 4B.

### Rationale

Composing `langsmith.anonymizer.create_anonymizer` with `DEFAULT_SECRET_RULES` plus targeted Indian PII rules follows Constitution Principle I (reuse SDK primitives) and Principle III (zero credential/PII leakage) while preserving full trace debuggability of queries, restaurant pairings, cost breakdowns, and coupons.

### Alternatives Considered

- **Custom recursive dict-walker in `bhookh`**: Rejected; duplicates `langsmith.anonymizer._extract_string_nodes` and risks missing `LangSmithSecret` handling or event-loop performance optimizations (`deque`).
- **Blindly matching all bare 10-digit `[6-9]\d{9}` or 6-digit `\d{6}` numbers**: Rejected; corrupts Swiggy/Zomato numeric `menu_item_id`, `restaurant_id`, and `address_id` values in tool traces.
- **Full I/O hiding (`hide_inputs=True, hide_outputs=True`) as default**: Rejected per Q2 (user wants full I/O with regex redaction by default, plus full-hide as an opt-in escape hatch; full-hide also disables LangSmith's automatic token/cost extraction).

---

## 4. Web PWA Feedback Flow (`POST /api/feedback` + SSE + UI)

### Decision

1. **SSE `result` Event Extension (`src/bhookh/web/models.py`)**:
   - Add `trace_id: str | None = None` to `CompareProgressEvent`.
   - Populate `trace_id=str(root_run_id)` **only** on the terminal `event == "result"` frame when LangSmith tracing is enabled; leave `trace_id=None` when tracing is disabled.
   - Backward-compatible for all existing SSE consumers and contract tests.
2. **HTTP Endpoint (`POST /api/feedback` in `src/bhookh/web/app.py`)**:
   - **Request DTO (`FeedbackRequest`)**:
     - `trace_id: UUID` (strict UUID validation via Pydantic v2; rejects arbitrary strings with `422`)
     - `score: Literal[0, 1]` (`1` = thumbs up, `0` = thumbs down)
     - `comment: str | None = Field(default=None, max_length=500)` (trimmed; empty/whitespace normalized to `None`)
   - **Response DTO (`FeedbackResponse`)**:
     - `status: Literal["recorded"] = "recorded"`
     - `feedback_id: str`
   - **Behavior & Status Codes**:
     - Returns `422` on invalid JSON or schema validation failure (matching `POST /api/compare`).
     - Returns `503` (`{"detail": "Feedback recording is unavailable because LangSmith tracing is disabled."}`) when tracing is off.
     - Scrubs `comment` via `redact_text(comment)` before submission.
     - Calls `await asyncio.to_thread(client.create_feedback, key="user_rating", score=req.score, comment=clean_comment, trace_id=req.trace_id, address=agent_address)` so cold `client.info` fetches or synchronous fallback POSTs never block the Starlette event loop.
     - Returns `200` with `FeedbackResponse` on success; catches LangSmith/HTTP errors and returns `502` with a sanitized error detail (no API keys or trace internals leaked).
     - Inherits `Cache-Control: no-store` automatically from `_ApiNoStoreMiddleware`, and `POST` requests already bypass the service worker (`sw.js` line 38: `if (request.method !== "GET") return;`).
3. **Web PWA Frontend (`index.html`, `app.js`, `styles.css`, `sw.js`)**:
   - Store `state.lastTraceId = payload.trace_id || null` and `state.feedbackSubmittedFor = null` when a `result` event arrives (and clear on new search / error).
   - **Tracing OFF (`trace_id == null`)**: Keep the feedback bar completely hidden (`class="hidden"`), preserving a zero-clutter UI.
   - **Tracing ON (`trace_id != null`)**: Render a compact, accessible feedback bar above `#disclaimer-box` (`"Was this comparison helpful?"` with Thumbs Up `👍` / Thumbs Down `👎` buttons + optional single-line comment input + Submit button).
   - Once submitted for a given `trace_id`, show confirmation state (`"Thanks for your feedback!"`) and disable duplicate submissions for that `trace_id` until a new comparison runs. On network/HTTP error, show a non-blocking error toast without discarding the comparison results.
   - Bump `CACHE_NAME` in `src/bhookh/web/static/sw.js` from `"bhookh-shell-v5"` to `"bhookh-shell-v6"` so installed PWAs pick up the updated static assets.

### Spike Evidence (`Client.create_feedback` in `langsmith 0.18.0`)

Offline inspection and execution of `Client.create_feedback` proved three critical facts:

1. **Passing `address=ls.agent_address(...)` is REQUIRED alongside `trace_id=`**:
   - Without `address` (and without `session_id`), `Client.create_feedback` invokes `_check_feedback_session_id(self.info)`, which emits a `LangSmithWarning` deprecation warning today and raises `ValueError` on SmithDB-only deployments.
   - With `trace_id=rid, address=ls.agent_address("bhookh", "local")`, `create_feedback` sets `run_id = trace_id`, passes the locator gate with zero warnings, and emits `"address": "lrn:agents/bhookh/environments/local"` on the wire.
2. **Non-blocking background batching with `trace_id=`**:
   - With `auto_batch_tracing=True` (the `Client` default) and `info.version >= "0.8.10"` + `use_multipart_endpoint=True`, `create_feedback(..., trace_id=rid, address=addr)` enqueues the feedback to the background multipart pipeline (`HTTP calls BEFORE flush: 0`, `POST /runs/multipart` after flush: `1`).
   - This eliminates UI latency and handles eventual consistency when feedback arrives seconds after the trace finishes.
3. **`create_feedback` does NOT run `client._anonymizer`**:
   - Confirmed in `langsmith/client.py`: `comment` is serialized directly into `FeedbackCreate`. Therefore `bhookh` MUST run its redactor on `comment` prior to calling `create_feedback`.

### Rationale

- Keeping `trace_id` on the SSE `result` frame (rather than adding a separate endpoint or embedding it inside `ComparisonResult`) preserves `ComparisonResult` as a pure UI/observability-agnostic domain model (Constitution Principle IV).
- Using `score: Literal[0, 1]` with `key="user_rating"` maps directly to LangSmith's built-in thumbs-up/down numeric feedback charts and aggregation filters.

### Alternatives Considered

- **Putting `trace_id` on `ComparisonResult` (`src/bhookh/models/comparison.py`)**: Rejected. Pollutes the domain model and CLI `--json` schema with an observability transport identifier, violating Clean Layering (Constitution Principle IV).
- **Allowing feedback submission without `trace_id` (session-level feedback)**: Rejected per Q4; feedback must attach to the exact comparison trace.
- **Calling `client.create_feedback` synchronously inside `async def`**: Rejected; cold `client.info` discovery or non-multipart fallback performs blocking `requests` I/O on the Starlette event loop.

---

## 5. CLI Flushing, Cost Tracking & Test Isolation

### Decision

1. **Explicit Client Flushing (`client.flush(timeout=5.0)`)**:
   - **Never rely solely on `langchain_core.tracers.langchain.wait_for_all_tracers()`** when using a custom `langsmith.Client`.
   - **CLI `compare`**: flush the managed `Client` (`flush_tracing(timeout=5.0)`) in a `finally:` block before `compare_command` exits.
   - **CLI `chat` REPL**: flush in a `finally:` block around the REPL loop (on `/exit`, `EOFError`, `KeyboardInterrupt`) so the final turn's traces are never truncated on process exit.
   - **Web PWA `serve`**: attach a Starlette `lifespan` async context manager to `create_web_app(...)` that calls `await asyncio.to_thread(flush_tracing, timeout=5.0)` on server shutdown (draining any pending traces and queued `/api/feedback` multipart batches).
   - **Flush failure resilience**: catch and log flush/timeout exceptions at the shutdown boundary (without crashing CLI output or masking a successful `ComparisonResult`).
2. **Thread Grouping (`thread_id`)**:
   - **CLI `compare`**: one fresh `str(ls.uuid7())` per invocation (single-turn trace).
   - **CLI `chat` REPL**: generate one `thread_id = str(ls.uuid7())` at `chat_command` startup and reuse it across all turns in that REPL session, passed via `tracing_context(metadata={"thread_id": thread_id, ...})` and `config["metadata"]["thread_id"]`.
   - **Web PWA `serve`**: accept optional `session_id: str | None = None` on `CompareRequest` (or generate a per-tab UUID in `app.js` via `sessionStorage` + `crypto.randomUUID()`), defaulting to a per-request `str(ls.uuid7())` when omitted, and forward it as `thread_id` so clarification follow-ups and multi-search browser sessions group cleanly into LangSmith Threads.
3. **Automatic Token & Cost Tracking**:
   - Rely on `langchain-google-genai 4.6.0`'s native `_get_ls_params()` and `AIMessage.usage_metadata` — **zero custom token/cost plumbing required**.
   - Tag every trace with structured, low-cardinality filter tags: pre-run `entrypoint:<cli|chat|web>`, `env:<local|development|staging|production>`, `model:<provider:model>`, plus post-run `intent:<query_intent>` and `platform:swiggy` / `platform:zomato` via `handle.record_outcome(result)`; attach `app="bhookh"`, `app_version`, `entrypoint`, `model`, `thread_id`, `has_address_override`, and post-run outcome metadata (`address_label`, `query_intent`, `winner`, `savings_inr` as `str(Decimal)`, `swiggy_status`, `zomato_status`, `clarification_needed`).
4. **Offline-Safe Test Isolation (`tests/conftest.py`)**:
   - Extend the `autouse=True` isolation fixture in `tests/conftest.py` (Constitution V & review-learning #4) to:
     1. Delete all LangSmith/LangChain tracing environment variables (`LANGSMITH_TRACING`, `LANGSMITH_TRACING_V2`, `LANGCHAIN_TRACING`, `LANGCHAIN_TRACING_V2`, `LANGSMITH_API_KEY`, `LANGCHAIN_API_KEY`, `LANGSMITH_ENDPOINT`, `LANGCHAIN_ENDPOINT`, `LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, `LANGCHAIN_SESSION`, `LANGSMITH_AGENT_ID`, `LANGSMITH_AGENT_ENVIRONMENT`, `LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS`, `LANGSMITH_WORKSPACE_ID`, `HOSTED_LANGSERVE_PROJECT_NAME`).
     2. Clear `langsmith.utils` LRU caches (`get_env_var.cache_clear()` if cached, `get_tracer_project.cache_clear()`).
     3. Reset any cached bhookh tracing client singleton (`reset_tracing_client()`).

### Spike Evidence

1. **`wait_for_all_tracers()` gap (Critical Catch)**:
   Inspection of `langchain_core.tracers.langchain.wait_for_all_tracers` in `langchain-core 1.9.5`:
   ```python
   def wait_for_all_tracers() -> None:
       """Wait for all tracers to finish."""
       if rt._CLIENT is not None:  # noqa: SLF001
           rt._CLIENT.flush()  # noqa: SLF001
   ```
   It **only** flushes `langsmith.run_trees._CLIENT` (the global default client), **not** a custom `Client` passed via `tracing_context(client=custom_client)`. Calling `custom_client.flush(timeout=5.0)` directly drained the background tracing queue (`tracing_queue.join()` with deadline + `flush_compressed_traces(timeout=remaining)`) cleanly in Spike 4A.
2. **Offline `Client` test pattern (`auto_batch_tracing=True`)**:
   When constructing an offline mocked `Client` with `auto_batch_tracing=True` in tests, `langsmith`'s background thread requires a complete `batch_ingest_config` dict in `info` (including `size_limit`, `size_limit_bytes`, `scale_up_qsize_trigger`, `scale_up_nthreads_limit`, `scale_down_nempty_trigger`); omitting `size_limit` caused a `KeyError` in `tracing_control_thread_func`. Providing the full static `info` dict in test fixtures makes both `auto_batch_tracing=False` and `auto_batch_tracing=True` tests 100% deterministic and offline.
3. **`langchain-google-genai 4.6.0` cost-tracking compatibility**:
   Verified `ChatGoogleGenerativeAI._get_ls_params()` returns:
   ```python
   {'ls_provider': 'google_genai', 'ls_model_name': 'gemini-2.5-flash', 'ls_model_type': 'chat', ...}
   ```
   (automatically stripping any `"models/"` prefix; `bhookh` does not hardcode `temperature=0`, so `ls_temperature` reflects the provider default when reported), and `LangChainTracer.on_llm_end` preserves `AIMessage.usage_metadata` (`input_tokens`, `output_tokens`, `total_tokens`, `input_token_details.cache_read`, `output_token_details.reasoning`) and `response_metadata.model_name` in the wire PATCH payload. LangSmith maps `(ls_provider, ls_model_name)` + `usage_metadata` directly to per-run and per-trace USD cost rollups.
4. **LRU caching in `langsmith.utils`**:
   Confirmed `langsmith.utils.get_tracer_project` uses `@functools.lru_cache(maxsize=1)`. Clearing it in `tests/conftest.py` prevents cross-test environment leakage.

### Rationale

- Explicit `client.flush(timeout=5.0)` guarantees bounded CLI exit latency (never hangs indefinitely if LangSmith is unreachable) while preventing lost spans in short-lived CLI processes.
- Reusing `langchain-google-genai`'s native metadata avoids brittle hardcoded token pricing tables (Constitution Principle I).
- Strict `autouse` env + cache clearing guarantees zero accidental outbound LangSmith traffic during `uv run pytest` (Constitution Principle V & `.agents/review-learnings.md` #4).

### Alternatives Considered

- **Calling `wait_for_all_tracers()` alone**: Rejected; proven by source inspection to be a no-op for custom `Client` instances, which would silently drop CLI traces on exit.
- **Unbounded `client.flush()` (`timeout=None`)**: Rejected; could hang `bhookh compare` indefinitely during network outages or firewall drops. A 5-second timeout bounds worst-case exit latency.
- **Wrapping every test in `ls.tracing_context(enabled=False)`**: Considered, but clearing env vars + LRU caches + client cache in `tests/conftest.py` is cleaner and avoids surprising unit tests that inspect `get_tracing_context()` directly.

---

## Summary of Key Architectural Contracts for Phase 1 Design (`plan.md`)

1. **New cohesive module**: `src/bhookh/observability/` (UI-agnostic core package per Constitution IV — never imports from `cli/` or `web/`):
   - `anonymizer.py`: `create_bhookh_anonymizer()` and `redact_text(text: str) -> str` (using `langsmith.anonymizer.create_anonymizer` + `DEFAULT_SECRET_RULES` + Indian PII & escaped-JSON rules, `max_depth=24`).
   - `tracing.py`: managed `Client` lifecycle (`get_tracing_client`, `flush_tracing`, `reset_tracing_client`), `build_agent_address`, `ComparisonEntrypoint`, `ComparisonTraceHandle` (`trace_id`, `thread_id`, `run_config`, `record_outcome`), `comparison_tracing_context(...)` yielding `ComparisonTraceHandle`, `TracingDisabledError`, and `record_user_feedback(...)`.
2. **Core integration seams**:
   - `src/bhookh/config.py`: 8 typed LangSmith settings (incl. optional `langsmith_workspace_id`) + 3 `exclude=True` legacy conflict fields (`langsmith_project`, `langchain_project`, `langchain_session`) + disabled-mode-tolerant `_normalize_values` and fail-fast `@model_validator(mode="after")`.
   - `src/bhookh/agent/graph.py`: `run_comparison(query, *, swiggy_address_id, zomato_address_id, address_hint_override, model_name, settings, entrypoint, thread_id)` accepts explicit required keyword-only parameters (per Constitution v1.1.0), delegates to `comparison_tracing_context`, passes `config=handle.run_config` to `graph.ainvoke(...)`, and calls `handle.record_outcome(result)`.
   - `src/bhookh/cli/compare_cmd.py`: `compare_command` and `chat_command` resolve `settings = get_settings()` once at each composition root and pass `settings`, `entrypoint`, and `thread_id` explicitly into `_execute_comparison(...)`; `compare_command` passes `entrypoint="cli", thread_id=None` and calls `flush_tracing(timeout=5.0)` in `finally:`; `chat_command` creates one session `thread_id = str(ls.uuid7())`, passes `entrypoint="chat"`, and flushes in `finally:`.
   - `src/bhookh/web/streaming.py`, `models.py`, `app.py`, `static/*`: `CompareRequest.session_id` (alongside `addresses` and `address_hint`), `CompareProgressEvent.trace_id`, `FeedbackRequest`/`FeedbackResponse`, `POST /api/feedback` (via `asyncio.to_thread` using injected `settings`), ASGI `lifespan` flush on shutdown, conditional PWA thumbs up/down + optional comment UI, and `sw.js` cache bump (`bhookh-shell-v5` → `bhookh-shell-v6`).
3. **Zero `os.environ` mutation** and **zero real network calls in tests**.
