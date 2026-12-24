# Observability & Tracing Interface Contract

**Feature**: `014-langsmith-observability`
**Package Boundary**: `src/bhookh/observability/` (UI-agnostic core package per Constitution Principle IV — MUST NOT import from `bhookh.cli` or `bhookh.web`)
**Verified SDK Stack**: `langsmith>=0.14.9` (locked & verified on `langsmith 0.18.0`, `langchain 1.7.0`, `langchain-core 1.9.5`, `langgraph 1.3.4`, `langchain-google-genai 4.6.0`)
**Global Invariant**: **Zero `os.environ` mutation.** All tracing activation, suppression, addressing, tagging, and metadata propagation flows explicitly through `langsmith.tracing_context(...)` and `RunnableConfig`.

---

## 1. Configuration Contract (`src/bhookh/config.py`)

`BhookhSettings` (frozen `pydantic_settings.BaseSettings`, `env_file=".env"`, `extra="ignore"`) exposes the following typed observability settings and constants:

```python
DEFAULT_LANGSMITH_ENDPOINT = "https://apac.api.smith.langchain.com"
DEFAULT_LANGSMITH_AGENT_ID = "bhookh"
DEFAULT_LANGSMITH_AGENT_ENVIRONMENT: Literal["local", "development", "staging", "production"] = "local"
```

### 1.1 Fields & Environment Variables

| `BhookhSettings` Field | Env Var | Type | Default | Notes |
|---|---|---|---|---|
| `langsmith_tracing` | `LANGSMITH_TRACING` | `bool` | `False` | Master opt-in switch; tracing is strictly off by default (`FR-001`). |
| `langsmith_api_key` | `LANGSMITH_API_KEY` | `SecretStr \| None` | `None` | Masked in `repr`/`str`; never logged, printed, or serialized (`FR-017`). |
| `langsmith_endpoint` | `LANGSMITH_ENDPOINT` | `str` | `"https://apac.api.smith.langchain.com"` | APAC default (`FR-003`); supports US (`https://api.smith.langchain.com`), EU (`https://eu.api.smith.langchain.com`), or other valid `http(s)://` endpoints. |
| `langsmith_workspace_id` | `LANGSMITH_WORKSPACE_ID` | `str \| None` | `None` | Optional workspace UUID/ID forwarded to `Client(workspace_id=...)` for org-scoped multi-workspace keys (`FR-004`). |
| `langsmith_agent_id` | `LANGSMITH_AGENT_ID` | `str` | `"bhookh"` | LangSmith Agent Addressing identifier; validated as a DNS label via `langsmith.agent_address(...)` (`FR-004`). |
| `langsmith_agent_environment` | `LANGSMITH_AGENT_ENVIRONMENT` | `Literal["local", "development", "staging", "production"]` | `"local"` | Standard LangSmith agent environment; case-normalized (`strip().lower()`). `local` and `production` are the primary documented operational environments (`FR-004`). |
| `langsmith_hide_inputs` | `LANGSMITH_HIDE_INPUTS` | `bool` | `False` | Opt-in privacy escape hatch suppressing all trace input payloads (`FR-016`). |
| `langsmith_hide_outputs` | `LANGSMITH_HIDE_OUTPUTS` | `bool` | `False` | Opt-in privacy escape hatch suppressing all trace output payloads (`FR-016`). |
| `langsmith_project` *(excluded)* | `LANGSMITH_PROJECT` | `str \| None` | `None` | `Field(default=None, exclude=True)`. Conflict-detection field only; never forwarded to LangSmith (`FR-005`). |
| `langchain_project` *(excluded)* | `LANGCHAIN_PROJECT` | `str \| None` | `None` | `Field(default=None, exclude=True)`. Conflict-detection field only; never forwarded to LangSmith (`FR-005`). |
| `langchain_session` *(excluded)* | `LANGCHAIN_SESSION` | `str \| None` | `None` | `Field(default=None, exclude=True)`. Conflict-detection field only; never forwarded to LangSmith (`FR-005`). |

### 1.2 Precedence Rule (Single Source of Truth)

Configuration resolves strictly via `pydantic-settings`:

1. Explicit constructor keyword arguments (used in programmatic wiring and tests)
2. Process shell environment variables
3. Local `.env` file in the working directory
4. Built-in defaults

`bhookh` MUST NOT implement fallback aliases (such as `LANGCHAIN_API_KEY` or `LANGCHAIN_TRACING_V2`) per Constitution Principles I and II.

### 1.3 Normalization & Fail-Fast Validation Rules

1. **Before-validation normalization (`_normalize_values`, `mode="before"`)**:
   - Strip leading/trailing whitespace from all string inputs; strip any trailing `/` from `langsmith_endpoint`; always lowercase `langsmith_agent_environment` (`"LOCAL"` → `"local"`, `"Production"` → `"production"`) before `Literal` validation.
   - **When `langsmith_tracing` is falsy (default)**: drop/ignore leftover blank or invalid `langsmith_*` overrides (e.g. an invalid `LANGSMITH_AGENT_ENVIRONMENT`, malformed `LANGSMITH_ENDPOINT`, missing `LANGSMITH_API_KEY`, or leftover `LANGSMITH_PROJECT` / `LANGCHAIN_PROJECT` / `LANGCHAIN_SESSION`) in `_normalize_values` so Pydantic field validation never blocks `BhookhSettings()` construction (`Spec Edge Case 1`).
   - **When `langsmith_tracing` is truthy**: preserve an explicitly provided blank/whitespace `langsmith_agent_id` (e.g. `LANGSMITH_AGENT_ID=""`) rather than dropping it to the `"bhookh"` default, so `@model_validator(mode="after")` fails fast on blank agent IDs (`FR-005`).
2. **When `langsmith_tracing` is `False` (default)**:
   - Missing `langsmith_api_key`, incomplete or invalid tracing overrides, and leftover `LANGSMITH_PROJECT` / `LANGCHAIN_PROJECT` / `LANGCHAIN_SESSION` values are ignored cleanly without raising validation errors.
   - Normal CLI and Web PWA usage MUST NOT be blocked by unrelated tracing variables.
3. **When `langsmith_tracing` is `True` (`@model_validator(mode="after")`)**:
   Validation MUST fail fast at `BhookhSettings` construction time with a clear, actionable `ValidationError` / `ValueError` for every condition below:
   - **Missing/blank API key**: `langsmith_api_key is None` or empty secret → `"LANGSMITH_API_KEY is required when LANGSMITH_TRACING=true."`
   - **Blank or invalid agent ID**: blank `langsmith_agent_id` or `langsmith.agent_address(langsmith_agent_id, langsmith_agent_environment)` raises `ValueError` (e.g., uppercase letters, spaces, underscores, >63 chars) → actionable error citing `LANGSMITH_AGENT_ID`.
   - **Unsupported environment**: `langsmith_agent_environment` outside `{"local", "development", "staging", "production"}` → Pydantic `ValidationError` listing allowed values.
   - **Malformed endpoint URL**: `langsmith_endpoint` fails `http://` / `https://` `HttpUrl` validation → actionable error citing `LANGSMITH_ENDPOINT`.
   - **Legacy project conflict**: any of `langsmith_project`, `langchain_project`, or `langchain_session` is non-empty (whether loaded from `.env` or shell environment) → fail fast with an explicit message naming the offending variable(s) and instructing the user to unset them because `bhookh` routes traces exclusively via LangSmith Agent Addressing (`LANGSMITH_AGENT_ID` + `LANGSMITH_AGENT_ENVIRONMENT`).

---

## 2. Public Python API Contract (`src/bhookh/observability/`)

### 2.1 `bhookh.observability.anonymizer`

#### `create_bhookh_anonymizer() -> Callable[[Any], Any]`

Builds and returns the deterministic LangSmith anonymizer callable configured for `bhookh`.

- **Implementation contract**:
  - Wraps `langsmith.anonymizer.create_anonymizer(rules, max_depth=24)`. (`max_depth=24` is mandatory so deeply nested LangGraph/LangChain `messages[].content[].args` payloads are fully traversed.)
  - Composes rules in strict precedence order:
    1. **Pre-rules**: extended Google API key pattern (`\bAIza[0-9A-Za-z_-]{30,}\b` before `DEFAULT_SECRET_RULES`'s fixed 35-char rule), `\"`-escaped and plain nested JSON secret fields (`access_token`, `refresh_token`, `client_secret`, `authorization_code`, `auth_code`, `api_key`, `auth_token`, `password`), and OAuth redirect URL query parameter `[?&]code=...` (explicitly **NOT** bare JSON key `"code"`, so coupon codes like `CouponApplied.code` remain intact).
    2. **SDK built-in rules**: `langsmith.anonymizer.DEFAULT_SECRET_RULES`.
    3. **`bhookh` PII rules**: email addresses, Indian phone numbers, structured address JSON keys, free-text unit/house patterns, free-text street/floor/sector patterns, Indian 6-digit PIN codes, and GPS coordinate keys.
- **Mutation safety**: LangSmith's `Client._hide_run_*` methods clone payloads via JSON serialization prior to invoking `self._anonymizer`; live application objects (`ComparisonResult`, state dicts) are never mutated.

#### `redact_text(text: str) -> str`

Applies the exact same ordered regex redaction rules to a single string and returns the redacted string.

- **Use cases**: scrubbing optional Web PWA feedback comments before calling `Client.create_feedback(...)` (because `create_feedback` bypasses `client._anonymizer`), and scrubbing diagnostic error messages.
- **Guarantees**: pure, deterministic, thread-safe, never raises on arbitrary Unicode input.

---

### 2.2 `bhookh.observability.tracing`

#### Types & Exceptions

```python
ComparisonEntrypoint = Literal["cli", "chat", "web"]

class TracingDisabledError(RuntimeError):
    """Raised when a tracing-only operation (e.g. feedback recording) is invoked while tracing is off."""
```

#### `ComparisonTraceHandle`

Returned by `comparison_tracing_context(...)` to connect a traced workflow execution with callers (CLI `compare`, CLI `chat`, Web PWA `stream_comparison`).

| Attribute / Method | Type / Signature | Contract |
|---|---|---|
| `trace_id` | `str \| None` | Stringified root run UUID (`str(langsmith.uuid7())`) when tracing is enabled; `None` when disabled. |
| `thread_id` | `str \| None` | Active session/thread correlation UUID string when tracing is enabled; `None` when disabled. |
| `run_config` | `dict[str, Any]` | `RunnableConfig`-compatible dict passed directly as `config=handle.run_config` to `graph.ainvoke(...)` / `graph.astream(...)`. When enabled: `{"metadata": {"thread_id": <thread_id>}}` (omits `run_id` so the compiled LangGraph nests cleanly under the outer `ls.trace("bhookh.compare", run_id=root_run_id)` root without a `run_id` collision). When disabled: `{}`. |
| `record_outcome(result: ComparisonResult) -> None` | method | Calls `root_run.add_tags(...)` and `root_run.add_metadata(...)` in-memory on the active outer `bhookh.compare` `RunTree` before `ls.trace(...)` exits, attaching post-run tags (`intent:...`, `platform:...`) and non-PII outcome metadata (`address_label`, `query_intent`, `winner`, `savings_inr`, `swiggy_status`, `zomato_status`, `clarification_needed`) in one non-blocking background multipart patch (with `dotted_order` and `address`). Strict no-op when `trace_id is None`. Catches and logs any LangSmith runtime error so comparison execution is never disrupted. |

> **Critical SDK invariants**:
> 1. `root_run_id` MUST be created via `langsmith.uuid7()` (which returns a stdlib `uuid.UUID`), **never** raw `uuid_utils.uuid7()` (which fails Pydantic v2 `uuid_type` validation inside `RunTree` and silently drops the root run).
> 2. `record_outcome` MUST mutate the active outer `RunTree` in-memory (`add_tags` / `add_metadata`) before `ls.trace(...)` closes rather than calling `client.update_run(...)` without `dotted_order`/`address`, which would perform a blocking synchronous `PATCH /runs/{id}` and risk 404 races against the background multipart queue.

#### `build_agent_address(settings: BhookhSettings) -> AgentAddress`

- **Returns**: `langsmith.agent_address(settings.langsmith_agent_id, settings.langsmith_agent_environment)` producing wire locator `lrn:agents/<agent_id>/environments/<env>` (default: `lrn:agents/bhookh/environments/local`).
- **Raises**: `ValueError` if `langsmith_agent_id` or `langsmith_agent_environment` violates LangSmith agent-addressing rules.
- **Invariant**: `bhookh` MUST NEVER pass `project_name` alongside `address` to `tracing_context`, `LangChainTracer`, or `Client.create_feedback`.

#### `get_tracing_client(settings: BhookhSettings) -> Client | None`

- **Returns**:
  - `None` if `settings.langsmith_tracing` is `False`.
  - A managed, thread-safe (`threading.Lock`-guarded) `langsmith.Client` instance when `settings.langsmith_tracing` is `True`, configured with:
    - `api_url=settings.langsmith_endpoint`
    - `api_key=settings.langsmith_api_key.get_secret_value()`
    - `workspace_id=settings.langsmith_workspace_id` (only when non-`None`)
    - `hide_inputs=settings.langsmith_hide_inputs`
    - `hide_outputs=settings.langsmith_hide_outputs`
    - `anonymizer=create_bhookh_anonymizer()` *(ALWAYS attached, even when `hide_inputs=True` and/or `hide_outputs=True`)*
- **Cache semantics**: Reuses the managed client while the effective tracing config tuple `(endpoint, api_key, workspace_id, hide_inputs, hide_outputs)` is unchanged; rebuilds cleanly if settings change.

#### `comparison_tracing_context(...) -> Iterator[ComparisonTraceHandle]`

```python
@contextmanager
def comparison_tracing_context(
    *,
    settings: BhookhSettings,
    entrypoint: ComparisonEntrypoint,
    model_name: str,
    has_address_override: bool,
    thread_id: str | None = None,
) -> Iterator[ComparisonTraceHandle]: ...
```

*(Constitution v1.1.0 Principle II compliance: `settings`, `entrypoint`, `model_name`, and `has_address_override` are required keyword-only parameters with zero lazy fallbacks; only `thread_id` is optional for single-shot callers.)*

- **Behavior when `settings.langsmith_tracing` is `False`**:
  - Enters `langsmith.tracing_context(enabled=False)` to deterministically suppress any ambient `LANGSMITH_TRACING=true` or `LANGCHAIN_TRACING_V2=true` shell variables.
  - Yields `ComparisonTraceHandle(trace_id=None, thread_id=None, run_config={})`.
  - Performs **zero** network calls and **zero** client instantiation.
- **Behavior when `settings.langsmith_tracing` is `True`**:
  - Obtains the managed `Client` via `get_tracing_client(settings)` and `address` via `build_agent_address(settings)`.
  - Allocates `root_run_id = langsmith.uuid7()` and `resolved_thread_id = thread_id or str(langsmith.uuid7())`.
  - Enters `langsmith.tracing_context(enabled=True, client=client, address=address, tags=pre_run_tags, metadata=pre_run_metadata)` and nests `langsmith.trace("bhookh.compare", run_type="chain", run_id=root_run_id, client=client)` inside it so `bhookh.compare` is the root run (`trace_id == str(root_run_id)`) and LangGraph + helper spans nest cleanly underneath with uniform `trace_id`, `address`, and `thread_id`.
  - Yields `ComparisonTraceHandle` bound to the active root `RunTree`, with `trace_id=str(root_run_id)`, `thread_id=resolved_thread_id`, and `run_config={"metadata": {"thread_id": resolved_thread_id}}`.
- **Concurrency & Async Safety**:
  - Backed by `ContextVar` inside `langsmith.tracing_context`; safe for concurrent Web PWA Starlette requests, parallel LangGraph fan-out nodes (`swiggy_node`, `zomato_node`), nested `create_agent()` subgraphs, and cross-task async generator teardown (SSE client disconnect).
- **Fault Isolation**:
  - Runtime observability errors during client setup or trace submission are caught and logged at the observability boundary; they MUST NOT crash or alter the food price comparison result (`FR-008`).

#### `flush_tracing(timeout: float = 5.0) -> None`

- **Behavior**:
  - Calls `client.flush(timeout=timeout)` directly on the active managed `langsmith.Client` (never relies solely on `langchain_core.tracers.langchain.wait_for_all_tracers()`, which only flushes `langsmith.run_trees._CLIENT` and is a no-op for custom clients).
  - No-op when no managed client has been created.
  - Bounds worst-case wait to `timeout` seconds (default `5.0`).
  - Catches and logs flush/timeout/network exceptions without propagating them and without writing to `stdout` (preserving CLI `--json` output cleanliness).
- **Mandatory Call Sites**:
  - `bhookh.cli.compare_cmd.compare_command`: `finally:` block before returning/exiting.
  - `bhookh.cli.compare_cmd.chat_command`: `finally:` block around the REPL loop (covers `/exit`, `EOFError`, `KeyboardInterrupt`).
  - `bhookh.web.app.create_web_app`: Starlette ASGI `lifespan` shutdown hook via `await asyncio.to_thread(flush_tracing, timeout=5.0)`.

#### `reset_tracing_client() -> None`

- Thread-safely clears the cached managed `langsmith.Client` singleton without issuing network requests. Used by `tests/conftest.py` to guarantee cross-test isolation.

#### `record_user_feedback(...) -> str`

```python
def record_user_feedback(
    settings: BhookhSettings,
    *,
    trace_id: UUID,
    score: Literal[0, 1],
    comment: str | None = None,
) -> str: ...
```

- **Preconditions**:
  - If `settings.langsmith_tracing` is `False`, raises `TracingDisabledError`.
- **Behavior**:
  - Scrubs `comment` via `redact_text(comment)` when `comment` is non-empty.
  - Calls `client.create_feedback(key="user_rating", score=score, comment=clean_comment, trace_id=trace_id, address=build_agent_address(settings))`.
  - Passing `address=` alongside `trace_id=` is **mandatory** in `langsmith 0.18.0` to avoid `_check_feedback_session_id` deprecation warnings and SmithDB `ValueError` rejections.
  - With `auto_batch_tracing=True` and `trace_id=`, LangSmith enqueues the feedback onto the non-blocking multipart pipeline when supported by the server.
- **Returns**: `str(feedback.id)` (created feedback identifier).
- **Raises**: `TracingDisabledError` when tracing is off; LangSmith/HTTP exceptions propagate to the web layer (`POST /api/feedback`) which converts them into a sanitized HTTP `502` response.
- **Async Usage**: ASGI handlers MUST invoke `record_user_feedback` via `await asyncio.to_thread(...)` so cold `client.info` discovery or synchronous fallback HTTP calls never block the event loop.

---

## 3. Trace Taxonomy Contract

### 3.1 Operation & Span Names (`FR-006`, `FR-009`)

| Hierarchy Level | Operation / Run Name | Source |
|---|---|---|
| Root trace | `bhookh.compare` | Outer `langsmith.trace("bhookh.compare", run_type="chain", run_id=root_run_id, client=client)` inside `comparison_tracing_context` (LangGraph `ainvoke`/`astream` nests underneath with uniform `trace_id`) |
| Query parsing stage | `parse_query` | LangGraph node (`create_parse_query_node`) |
| Swiggy Food lookup stage | `swiggy_node` | LangGraph parallel fan-out node (`create_platform_node(Platform.SWIGGY)`) |
| Zomato lookup stage | `zomato_node` | LangGraph parallel fan-out node (`create_platform_node(Platform.ZOMATO)`) |
| Nested agent, model & tool runs | LangChain / MCP default names (`LangGraph`, model name, MCP tool names) | Automatically nested under `parse_query`, `swiggy_node`, `zomato_node` (client-side MCP tool invocations only; external Swiggy/Zomato servers are not traced) |
| Synthesis stage | `synthesize` | LangGraph fan-in node (`synthesize_node`) |
| Delivery address resolution helper | `bhookh.resolve_delivery_location` | Deterministic helper span (`langsmith.trace("bhookh.resolve_delivery_location", run_type="chain")` in `src/bhookh/agent/nodes.py`, keeping `mcp/addresses.py` LangSmith-free) |
| Winner & savings helper | `bhookh.compute_winner_and_savings` | Deterministic helper span (`langsmith.trace("bhookh.compute_winner_and_savings", run_type="chain")` in `src/bhookh/agent/nodes.py`, keeping `models/comparison.py` LangSmith-free) |

All child runs within one comparison share a uniform `trace_id == str(root_run_id)`, wire `address == "lrn:agents/<agent_id>/environments/<env>"`, and `session_name == None`.

### 3.2 Searchable Tags (`FR-010`)

Low-cardinality, colon-delimited tags attached to every root comparison trace:

| Lifecycle Phase | Tag Pattern | Allowed / Example Values |
|---|---|---|
| Pre-run | `entrypoint:<value>` | `entrypoint:cli`, `entrypoint:chat`, `entrypoint:web` |
| Pre-run | `env:<value>` | `env:local`, `env:development`, `env:staging`, `env:production` |
| Pre-run | `model:<value>` | e.g. `model:google_genai:gemini-2.5-flash` |
| Post-run (`record_outcome`) | `intent:<value>` | `intent:specific_dish`, `intent:craving_discovery`, `intent:multi_item_meal`, `intent:order_attempt` |
| Post-run (`record_outcome`) | `platform:<value>` | `platform:swiggy`, `platform:zomato` (emitted for each platform queried in the run; omitted when short-circuited on `order_attempt`) |

### 3.3 Structured Non-PII Metadata (`FR-011`)

| Lifecycle Phase | Metadata Key | Type | Contract & Privacy Policy |
|---|---|---|---|
| Pre-run | `app` | `str` | Constant `"bhookh"`. |
| Pre-run | `app_version` | `str` | `bhookh.__version__` (e.g. `"0.1.0"`). |
| Pre-run | `entrypoint` | `str` | `"cli"`, `"chat"`, or `"web"`. |
| Pre-run | `model` | `str` | Effective `provider:model` identifier. |
| Pre-run | `thread_id` | `str` | Propagated to root and every child run for LangSmith Threads grouping. |
| Pre-run | `has_address_override` | `bool` | `True` if user passed any explicit per-platform address selector (`--swiggy-address`, `--zomato-address`, `request.addresses.swiggy`, `request.addresses.zomato`) or shared address hint (`--address`, `request.address_hint`), else `False`. |
| Post-run (`record_outcome`) | `address_label` | `str \| None` | **Label only** extracted from `ComparisonResult.resolved_addresses[platform].label` (e.g. `"Home"`, `"Work"`, `"Other"`; when Swiggy and Zomato resolve to different labels, emit `"swiggy:<label>, zomato:<label>"`; `None` when `resolved_addresses` is empty). MUST NEVER use `ResolvedAddress.display_name`, `formatted_address`, or `badge` (which can include building/society names or slugs). |
| Post-run (`record_outcome`) | `query_intent` | `str` | `result.query.intent.value`. |
| Post-run (`record_outcome`) | `winner` | `str \| None` | Top comparison winner: `"swiggy"`, `"zomato"`, `"tie"` (when both available and `savings_inr == Decimal("0.00")`), or `None` (not comparable / refusal / clarification). |
| Post-run (`record_outcome`) | `savings_inr` | `str \| None` | **Exact `str(Decimal)`** quantized to 2 decimal places (e.g. `"42.50"`, `"0.00"`) or `None`. MUST NEVER be serialized as `float` (Constitution Principle III). |
| Post-run (`record_outcome`) | `swiggy_status` | `str \| None` | Top comparison Swiggy `PlatformQuoteStatus.value` (e.g. `"available"`, `"closed"`, `"platform_error"`) or `None` if not queried. |
| Post-run (`record_outcome`) | `zomato_status` | `str \| None` | Top comparison Zomato `PlatformQuoteStatus.value` or `None` if not queried. |
| Post-run (`record_outcome`) | `clarification_needed` | `bool` | `result.clarification_needed`. |

### 3.4 Session Thread Propagation (`FR-012`)

- **CLI `compare`**: Generates one fresh `thread_id = str(langsmith.uuid7())` per invocation.
- **CLI `chat`**: Generates one `thread_id = str(langsmith.uuid7())` when `chat_command` starts and passes it into every turn of that REPL session so consecutive queries and follow-up clarifications group under one LangSmith thread.
- **Web PWA `serve`**: Uses `CompareRequest.session_id` (per-tab UUID persisted in browser `sessionStorage`) as `thread_id`; falls back to a fresh `str(langsmith.uuid7())` if a direct API caller omits `session_id`.

### 3.5 Token Usage & Cost Visibility (`FR-013`)

- Model runs rely on `langchain-google-genai`'s native `_get_ls_params()` (`ls_provider`, `ls_model_name`, `ls_model_type`) and `AIMessage.usage_metadata` (`input_tokens`, `output_tokens`, `total_tokens`, `input_token_details.cache_read`, `output_token_details.reasoning`).
- `bhookh` maintains zero hardcoded model pricing tables; LangSmith computes USD cost from reported `(ls_provider, ls_model_name)` + `usage_metadata`.
- **Escape-hatch tradeoff**: Setting `LANGSMITH_HIDE_OUTPUTS=true` causes LangSmith's client to replace LLM run `outputs` with `{}`, which omits `outputs.generations[...].usage_metadata` and disables automatic LangSmith token/cost rollups while `LANGSMITH_HIDE_OUTPUTS=true` is active.

---

## 4. Privacy, Redaction & Test Isolation Contract

### 4.1 Default Redaction vs. Non-PII Preservation Matrix (`FR-014`, `FR-015`)

| Category | MUST Be Redacted | Replacement Token | MUST Be Preserved |
|---|---|---|---|
| **API Keys & Auth Secrets** | `DEFAULT_SECRET_RULES` + extended `AIza[0-9A-Za-z_-]{30,}`, `lsv2_*`, `sk-*`, `Bearer ...`, JWTs (`eyJ...`), `Authorization`/`x-api-key` headers, URL credentials, OAuth redirect URL query param `[?&]code=...`, plain and `\"`-escaped JSON OAuth/secret keys (`access_token`, `refresh_token`, `client_secret`, `authorization_code`, `auth_code`, `api_key`, `auth_token`, `password`) | `[SECRET_DETECTED]` | Coupon codes in bare JSON `"code"` (`CouponApplied.code`, e.g. `{"code": "FLAT150"}`), `token_usage`, `input_tokens`, `output_tokens`, `total_tokens`, non-secret tool/model metadata |
| **Email Addresses** | Standard RFC-like email patterns (`user@domain.tld`) | `[EMAIL_REDACTED]` | Restaurant/dish text, URLs without `@` |
| **Indian Phone Numbers** | `+91`/`0`-prefixed 10-digit `[6-9]...` (optional space/hyphen), formatted 5+5 `[6-9]\d{4}[\s-]\d{5}`, contextual `phone\|mobile\|contact\|tel\|whatsapp\|call` + 10-digit `[6-9]\d{9}` (plain & `\"`-escaped JSON) | `[PHONE_REDACTED]` | Bare 10-digit numeric Swiggy/Zomato `menu_item_id`, `restaurant_id`, `address_id` values |
| **Structured Address Fields** | Plain & `\"`-escaped JSON values for keys `formatted_address`, `building_or_society`, `addressLine`, `address_line`, `fullAddress`, `location_name`, `street_address`, `delivery_address`, `house_no`, `flat_no`, `door_no`, plus `"display_name"` compound suffixes after `" — "` | `[ADDRESS_REDACTED]` | Delivery labels `addressTag`/`label` (`"Home"`, `"Work"`) and non-PII `address_label` metadata |
| **Free-Text Unit / House Details** | Unit prefixes (`flat`, `apt`, `apartment`, `house`, `h.no`, `door`, `plot`, `unit`, `room`, `suite`, `wing`, `block`, `tower`) followed by a digit-bearing identifier | `[ADDRESS_UNIT_REDACTED]` | Digit-free restaurant/dish names: `"House of Biryani"`, `"Flat White Cafe"`, `"Roomali Roti"`, `"Plot Twist Burger"` |
| **Free-Text Street / Floor / Sector** | Numbered street/floor/locality tokens (`3rd Floor`, `12th Main`, `4th Cross`, `Sector 14`, `Phase 2`, `Lane 5`, `Road`) | `[ADDRESS_STREET_REDACTED]` | ETAs (`"25-30 mins"`), quantities (`"2x Biryani"`), portion sizes (`"500ml"`) |
| **Indian 6-Digit PIN Codes** | Contextual 6-digit `[1-8]\d{5}` (after `PIN`, `, `, `- `, or space, not followed by decimal) | `[PIN_REDACTED]` | Bare JSON `"restaurant_id": "426730"`, INR amounts (`₹365.50`, `₹1,245.00`) |
| **GPS Coordinates** | JSON/KV `lat\|lng\|lon\|latitude\|longitude` with `>= 3` fractional digits | `[COORD_REDACTED]` | `rating: 4.5`, `distance_km: 2.3`, 2-decimal INR amounts |

### 4.2 Interaction with `LANGSMITH_HIDE_INPUTS` / `LANGSMITH_HIDE_OUTPUTS` (`FR-016`)

- When `langsmith_hide_inputs=True`: `Client._hide_run_inputs` replaces every run's `inputs` with `{}`.
- When `langsmith_hide_outputs=True`: `Client._hide_run_outputs` replaces every run's `outputs` with `{}`.
- `anonymizer=create_bhookh_anonymizer()` MUST STILL be attached to `Client` so `error` payloads and `metadata` remain scrubbed in all modes.
- Trace hierarchy, operation names, latencies, tags, and non-PII metadata remain intact regardless of hide flags.

### 4.3 Offline-Safe Test Isolation Contract (`tests/conftest.py`, `FR-018`)

The existing `autouse=True` isolation fixture in `tests/conftest.py` MUST enforce offline determinism even when a developer has LangSmith tracing enabled in `.env` or their active shell:

1. Keep `BhookhSettings.model_config["env_file"] = None` unless decorated with `@pytest.mark.use_real_dotenv`.
2. Delete all 17 tracing/project environment variables via `monkeypatch.delenv(..., raising=False)` on every test:
   - `LANGSMITH_TRACING`, `LANGSMITH_TRACING_V2`, `LANGCHAIN_TRACING`, `LANGCHAIN_TRACING_V2`
   - `LANGSMITH_API_KEY`, `LANGCHAIN_API_KEY`
   - `LANGSMITH_ENDPOINT`, `LANGCHAIN_ENDPOINT`
   - `LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, `LANGCHAIN_SESSION`
   - `LANGSMITH_AGENT_ID`, `LANGSMITH_AGENT_ENVIRONMENT`
   - `LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS`
   - `LANGSMITH_WORKSPACE_ID`, `HOSTED_LANGSERVE_PROJECT_NAME`
3. Clear `langsmith.utils` LRU caches (`get_tracer_project.cache_clear()` and `get_env_var.cache_clear()` when present).
4. Call `reset_tracing_client()` before and after each test so no cached `langsmith.Client` leaks across test cases.
5. **Existing Web Test-Double Contract**: `_FakeGraph.astream` in `tests/contract/test_web_api.py` and `tests/unit/test_web_streaming.py` MUST accept `config: dict[str, Any] | None = None` to match LangGraph's `CompiledStateGraph.astream(input, config=..., stream_mode=...)` signature.
