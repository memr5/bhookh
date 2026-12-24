# Data Model: LangSmith Tracing & Observability (`014-langsmith-observability`)

This document defines every configuration model, runtime trace handle, metadata/tag taxonomy, redaction policy, and HTTP/SSE DTO introduced or extended by feature `014-langsmith-observability`. All types target Python 3.12+ and Pydantic v2, preserving `Decimal` monetary precision (serialized as exact strings in trace metadata) and strict secret hygiene.

---

## 1. Observability Configuration (`ObservabilityConfig` on `BhookhSettings`)

**Location**: `src/bhookh/config.py` (fields directly on frozen `BhookhSettings(BaseSettings)`, `env_file=".env"`, `extra="ignore"`, `frozen=True`).

### Module Constants

```python
DEFAULT_LANGSMITH_ENDPOINT = "https://apac.api.smith.langchain.com"
DEFAULT_LANGSMITH_AGENT_ID = "bhookh"
DEFAULT_LANGSMITH_AGENT_ENVIRONMENT: Literal["local", "development", "staging", "production"] = "local"
```

### Fields on `BhookhSettings`

| Field | Env Var | Python Type | Default | Included in `model_dump()`? | Validation & Purpose |
|---|---|---|---|---|---|
| `langsmith_tracing` | `LANGSMITH_TRACING` | `bool` | `False` | Yes | Master opt-in switch. Strictly `False` by default (zero outbound telemetry). |
| `langsmith_api_key` | `LANGSMITH_API_KEY` | `SecretStr \| None` | `None` | Yes (masked) | Protected LangSmith API key. Never logged, printed, or serialized in plaintext. Required (non-blank) when `langsmith_tracing=True`. |
| `langsmith_endpoint` | `LANGSMITH_ENDPOINT` | `str` | `"https://apac.api.smith.langchain.com"` | Yes | LangSmith API base URL. Defaults to APAC; configurable for US (`https://api.smith.langchain.com`) or EU (`https://eu.api.smith.langchain.com`). Stripped of trailing `/`; must parse as `http://` or `https://` `HttpUrl` when `langsmith_tracing=True`. |
| `langsmith_workspace_id` | `LANGSMITH_WORKSPACE_ID` | `str \| None` | `None` | Yes | Optional workspace UUID/identifier for multi-workspace org-scoped API keys; forwarded to `Client(workspace_id=...)` when set. |
| `langsmith_agent_id` | `LANGSMITH_AGENT_ID` | `str` | `"bhookh"` | Yes | Agent Addressing identifier. Must be non-blank and accepted by `langsmith.agent_address(id, env)` (valid DNS label: lowercase alphanumeric/hyphens, ≤63 chars) when `langsmith_tracing=True`. |
| `langsmith_agent_environment` | `LANGSMITH_AGENT_ENVIRONMENT` | `Literal["local", "development", "staging", "production"]` | `"local"` | Yes | Target LangSmith agent environment (`local` and `production` documented as primary operational environments). Whitespace-stripped and lowercased in `_normalize_values`. |
| `langsmith_hide_inputs` | `LANGSMITH_HIDE_INPUTS` | `bool` | `False` | Yes | Opt-in privacy escape hatch suppressing all trace input payloads (`inputs={}`). |
| `langsmith_hide_outputs` | `LANGSMITH_HIDE_OUTPUTS` | `bool` | `False` | Yes | Opt-in privacy escape hatch suppressing all trace output payloads (`outputs={}`). |
| `langsmith_project` | `LANGSMITH_PROJECT` | `str \| None` | `None` | **No (`exclude=True`)** | Excluded legacy conflict detector. Must be unset/blank when `langsmith_tracing=True`. |
| `langchain_project` | `LANGCHAIN_PROJECT` | `str \| None` | `None` | **No (`exclude=True`)** | Excluded legacy conflict detector. Must be unset/blank when `langsmith_tracing=True`. |
| `langchain_session` | `LANGCHAIN_SESSION` | `str \| None` | `None` | **No (`exclude=True`)** | Excluded legacy conflict detector. Must be unset/blank when `langsmith_tracing=True`. |

### Configuration Validation Rules

1. **Pre-validation normalization (`_normalize_values`, `mode="before"`)**:
   - Always normalize `langsmith_agent_environment` via `strip().lower()` (when present as a non-empty string).
   - Strip trailing `/` from `langsmith_endpoint` when present as a non-empty string.
   - **When `langsmith_tracing` is falsy (the default — `False`, unset, `"0"`, `"false"`, `""`)**: drop/ignore any invalid or blank `langsmith_*` overrides (including leftover `LANGSMITH_AGENT_ENVIRONMENT=invalid`, blank `LANGSMITH_AGENT_ID=""`, malformed `LANGSMITH_ENDPOINT`, or leftover legacy project variables) prior to Pydantic field validation so `BhookhSettings()` never raises a `ValidationError` while tracing is off (Spec Edge Case 1).
   - **When `langsmith_tracing` is truthy**: strip leading/trailing whitespace from all string inputs and drop blank strings for optional fields, **except** preserve an explicitly provided blank/whitespace `langsmith_agent_id` (e.g. `LANGSMITH_AGENT_ID=""` or `"   "`) as `""` rather than dropping it to the `"bhookh"` default so FR-005 fails fast on blank agent IDs.
2. **Post-validation fail-fast (`@model_validator(mode="after")`, active ONLY when `langsmith_tracing is True`)**:
   - **Missing API key**: If `langsmith_api_key is None` or `not langsmith_api_key.get_secret_value().strip()`, raise `ValueError("LANGSMITH_API_KEY is required when LANGSMITH_TRACING=true.")`.
   - **Malformed endpoint**: Validate `langsmith_endpoint` via Pydantic `TypeAdapter(HttpUrl)` (requiring `http` or `https` scheme and valid host) and normalize by stripping trailing `/`.
   - **Invalid agent ID or environment**: Call `langsmith.agent_address(self.langsmith_agent_id, self.langsmith_agent_environment)`; surface any `ValueError` / `LangSmithUserError` with actionable remediation.
   - **Legacy project conflict**: If any of `langsmith_project`, `langchain_project`, or `langchain_session` is non-empty, raise `ValueError` naming the conflicting variable(s) and instructing the user to unset them when using LangSmith Agent Addressing (`LANGSMITH_AGENT_ID` / `LANGSMITH_AGENT_ENVIRONMENT`).

### Configuration State Machine

```text
  [Load env + .env via BhookhSettings]
                 │
        ┌────────┴─────────┐
        ▼                  ▼
  tracing=False       tracing=True
        │                  │
        ▼           ┌──────┴──────────────┐
   [DISABLED]       ▼                     ▼
  - No Client    All checks pass     Any check fails
  - enabled=False   │                     │
  - Zero network    ▼                     ▼
               [ENABLED_VALID]     [MISCONFIGURED]
               - Managed Client    - Raises ValidationError
               - APAC / custom URL   before comparison /
               - AgentAddress        server startup
```

---

## 2. Trace Context, Taxonomy & Metadata (`TraceContext` / `TraceMetadata`)

**Location**: `src/bhookh/observability/tracing.py` (and helper spans in `src/bhookh/agent/nodes.py`).

### Entrypoint Type

```python
ComparisonEntrypoint = Literal["cli", "chat", "web"]
```

### Operation Name Taxonomy (FR-009)

| Span Role | Operation Name | Run Type | Origin |
|---|---|---|---|
| Root comparison trace | `bhookh.compare` | `chain` | Outer `ls.trace("bhookh.compare", run_type="chain", run_id=root_run_id, client=client)` inside `comparison_tracing_context` (compiled LangGraph nests underneath with uniform `trace_id`) |
| Query parser stage | `parse_query` | `chain` | LangGraph node (`create_parse_query_node`) |
| Swiggy Food worker stage | `swiggy_node` | `chain` | LangGraph node (`create_platform_node(Platform.SWIGGY)`) |
| Zomato worker stage | `zomato_node` | `chain` | LangGraph node (`create_platform_node(Platform.ZOMATO)`) |
| Synthesis stage | `synthesize` | `chain` | LangGraph node (`synthesize_node`) |
| Delivery address resolution helper | `bhookh.resolve_delivery_location` | `chain` | `ls.trace(...)` wrapper in `agent/nodes.py` |
| Winner & savings calculation helper | `bhookh.compute_winner_and_savings` | `chain` | `ls.trace(...)` wrapper in `agent/nodes.py` |
| Nested agent LLM / MCP tool runs | Provider / MCP tool names | `llm` / `tool` | Automatic via `create_agent()` + `langchain-core` callback propagation |

### Searchable Tag Set (FR-010)

Low-cardinality, colon-delimited tags attached to the root trace:

| Phase | Tag Format | Allowed Values / Example |
|---|---|---|
| Pre-run | `entrypoint:<value>` | `entrypoint:cli`, `entrypoint:chat`, `entrypoint:web` |
| Pre-run | `env:<value>` | `env:local`, `env:development`, `env:staging`, `env:production` |
| Pre-run | `model:<value>` | e.g. `model:google_genai:gemini-2.5-flash` |
| Post-run (`record_outcome`) | `intent:<value>` | `intent:specific_dish`, `intent:multi_item_meal`, `intent:craving_discovery`, `intent:order_attempt` |
| Post-run (`record_outcome`) | `platform:<value>` | `platform:swiggy` and/or `platform:zomato` (emitted for each platform queried in the comparison) |

### Structured Non-PII Metadata Schema (`TraceMetadata`, FR-011 & FR-012)

| Key | Python Type | Phase | Privacy / Format Invariant |
|---|---|---|---|
| `app` | `Literal["bhookh"]` | Pre-run | Constant `"bhookh"`. |
| `app_version` | `str` | Pre-run | Package version from `bhookh.__version__`. |
| `entrypoint` | `ComparisonEntrypoint` | Pre-run | `"cli"`, `"chat"`, or `"web"`. |
| `model` | `str` | Pre-run | Effective `provider:model` identifier used for the run. |
| `thread_id` | `str` | Pre-run | Session correlation UUIDv7/UUID string (propagated via both `tracing_context` and `RunnableConfig["metadata"]["thread_id"]`). |
| `has_address_override` | `bool` | Pre-run | Boolean indicator only (`True` when any per-platform selector `--swiggy-address` / `--zomato-address` / `request.addresses.swiggy` / `request.addresses.zomato` or shared hint `--address` / `request.address_hint` is provided); never stores raw address selector/hint text or badges (which could contain a building/society slug or street substring). |
| `address_label` | `str \| None` | Post-run | Short non-PII saved label only, extracted directly from `ComparisonResult.resolved_addresses[platform].label` (e.g. `"Home"`, `"Work"`; if Swiggy and Zomato resolved to different labels, e.g. `"swiggy:Home, zomato:Work"`); **never** `display_name`, `formatted_address`, or `badge`. |
| `query_intent` | `str` | Post-run | `result.query.intent.value`. |
| `winner` | `Literal["swiggy", "zomato", "tie"] \| None` | Post-run | Primary comparison winner when comparable; `None` if unavailable/uncomparable/refused. |
| `savings_inr` | `str \| None` | Post-run | Exact `str(Decimal)` (e.g. `"42.50"`) when winner & savings exist; **never** `float`. |
| `swiggy_status` | `str \| None` | Post-run | Primary `PlatformQuoteStatus.value` for Swiggy (e.g. `"available"`, `"closed"`, `"platform_error"`, `"auth_required"`), or `None` if not queried (e.g. `order_attempt`). |
| `zomato_status` | `str \| None` | Post-run | Primary `PlatformQuoteStatus.value` for Zomato, or `None` if not queried. |
| `clarification_needed` | `bool` | Post-run | `bool(result.clarification_needed)`. |

### Session Thread Semantics (`thread_id`)

| Entrypoint | Generator | Lifetime & Scope |
|---|---|---|
| CLI `compare` | `str(langsmith.uuid7())` | Fresh per invocation (1 turn = 1 thread). |
| CLI `chat` | `str(langsmith.uuid7())` | Created once at `chat_command` start; reused across every query & clarification follow-up turn until REPL exits. |
| Web PWA `serve` | Browser `sessionStorage["bhookh_tab_session_id"]` (`crypto.randomUUID()`) → `CompareRequest.session_id` | Shared across all comparisons in the same browser tab; isolated across distinct tabs. Direct API callers omitting `session_id` receive a fresh `str(langsmith.uuid7())`. |

### Token & Cost Attribution (FR-013)

Recorded automatically on child LLM runs by `langchain-google-genai` + `LangChainTracer` without custom schema fields:
- Model identity: `ls_provider`, `ls_model_name`, `ls_model_type` (and provider-default `ls_temperature` when reported; `bhookh` does not hardcode `temperature=0`).
- Usage counters: `AIMessage.usage_metadata` (`input_tokens`, `output_tokens`, `total_tokens`, `input_token_details.cache_read`, `output_token_details.reasoning`).
- Latency: run `start_time` / `end_time` timestamps managed by LangSmith `RunTree`.

---

## 3. Redaction Rules & Anonymizer Policy (`RedactionRule` / `AnonymizerPolicy`)

**Location**: `src/bhookh/observability/anonymizer.py`

### Rule Representation

```python
RedactionRule = tuple[re.Pattern[str], str | Callable[[re.Match[str]], str]]
```

Compiled once at module load and passed to `langsmith.anonymizer.create_anonymizer(rules, max_depth=24)`.

### Ordered Pipeline (`AnonymizerPolicy`)

| Layer | Rule Group | Replacement Token | Target Patterns | Non-PII Preservation Guarantee |
|---|---|---|---|---|
| **1. Pre-rules** | Extended Google API Key | `[SECRET_DETECTED]` | `\bAIza[0-9A-Za-z_-]{30,}\b` (fixes `DEFAULT_SECRET_RULES` 35-char suffix truncation) | No false positives on food/domain strings. |
| **1. Pre-rules** | Escaped-JSON OAuth / Secret Fields & OAuth Redirect `code` | Preserves key / URL param name, replaces value with `[SECRET_DETECTED]` | Escaped/plain JSON keys `access_token`, `refresh_token`, `client_secret`, `authorization_code`, `auth_code`, `api_key`, `auth_token`, `password` (handles `\"`-escaped nested MCP JSON strings) plus OAuth redirect URL query param `[?&]code=...` | Negative lookahead preserves `token_usage`, `input_tokens`, `output_tokens`; explicitly **does NOT** match bare JSON `"code"` so `CouponApplied.code` (e.g. `{"code": "FLAT150"}`) stays intact. |
| **2. Built-in Secrets** | `langsmith.anonymizer.DEFAULT_SECRET_RULES` | `[SECRET_DETECTED]` (SDK default) | LangSmith (`lsv2_*`), Anthropic, OpenAI (`sk-*`), AWS, GitHub, JWT (`eyJ...`), PEM private keys, `Authorization` / `x-api-key` headers, `Bearer <token>`, URL credentials, contextual `KEY=value` | Preserves standard JSON structure and numeric fields. |
| **3. Indian PII** | Email Addresses | `[EMAIL_REDACTED]` | `\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b` | Preserves URLs without `@` and all menu/restaurant text. |
| **3. Indian PII** | Indian Phone Numbers | `[PHONE_REDACTED]` | `+91`/`0`-prefixed 10-digit `[6-9]...`, formatted 5+5 `[6-9]\d{4}[\s-]\d{5}`, and contextual `phone\|mobile\|contact\|tel\|whatsapp\|call` + 10-digit `[6-9]\d{9}` (supports escaped quotes) | Does **not** alter bare 10-digit Swiggy/Zomato `menu_item_id`, `restaurant_id`, or `address_id`. |
| **3. Indian PII** | Structured Address Fields | Preserves key, replaces value with `[ADDRESS_REDACTED]` (and scrubs ` — <building>` suffix on `display_name`) | JSON keys `formatted_address`, `building_or_society`, `addressLine`, `address_line`, `fullAddress`, `location_name`, `street_address`, `delivery_address`, `house_no`, `flat_no`, `door_no` (plain & `\"`-escaped), plus `"display_name"` compound suffixes after `" — "` | Preserves `addressTag`/`label` (`"Home"`, `"Work"`) and short non-PII labels. |
| **3. Indian PII** | Free-Text Unit / House / Flat | `[ADDRESS_UNIT_REDACTED]` | Digit-anchored unit/flat/apt/house/door/plot/room/suite/wing/block/tower pattern | Requiring a digit preserves `"House of Biryani"`, `"Flat White Cafe"`, `"Roomali Roti"`, `"Plot Twist Burger"`. |
| **3. Indian PII** | Free-Text Street / Floor / Sector | `[ADDRESS_STREET_REDACTED]` | `\b\d+(?:st\|nd\|rd\|th)?\s+(?:floor\|flr\|main\|cross\|phase\|sector\|block\|stage\|lane\|road\|rd\|street\|st\|avenue\|ave)\b` | Preserves `"25-30 mins"`, `"2x Biryani"`, `"500ml"`. |
| **3. Indian PII** | Indian 6-Digit PIN Codes | `[PIN_REDACTED]` | Contextual `[1-8]\d{5}\b(?!\.\d)` preceded by `PIN`, `, `, `- `, or space | Preserves bare JSON `"restaurant_id": "426730"` and INR prices (`₹365.50`). |
| **3. Indian PII** | High-Precision GPS Coordinates | Preserves key, replaces value with `[COORD_REDACTED]` | `lat\|lng\|lon\|latitude\|longitude` with `>=3` fractional digits | Preserves `rating: 4.5`, `distance_km: 2.3`, and 2-decimal INR amounts. |

### Privacy Surface Matrix

| Surface | Default (`hide_inputs=False`, `hide_outputs=False`) | Escape Hatch (`hide_inputs=True`, `hide_outputs=True`) |
|---|---|---|
| Run `inputs` | Scrubbed via `create_bhookh_anonymizer()` (`max_depth=24`) | Omitted (`{}`) |
| Run `outputs` | Scrubbed via `create_bhookh_anonymizer()` (`max_depth=24`) | Omitted (`{}`) *(disables LangSmith token/cost rollups)* |
| Run `error` | Scrubbed via `create_bhookh_anonymizer()` | **Still scrubbed** via `create_bhookh_anonymizer()` |
| Run `metadata` | Scrubbed via `create_bhookh_anonymizer()` | **Still scrubbed** via `create_bhookh_anonymizer()` |
| Feedback `comment` | Scrubbed via `redact_text(comment)` before `create_feedback()` | **Still scrubbed** via `redact_text(comment)` |

---

## 4. Comparison Trace Handle & SSE Propagation (`ComparisonTraceHandle`)

### `ComparisonTraceHandle` (`src/bhookh/observability/tracing.py`)

Lightweight dataclass yielded by `comparison_tracing_context(...)`:

| Field / Method | Type | Behavior When Tracing Disabled | Behavior When Tracing Enabled |
|---|---|---|---|
| `trace_id` | `str \| None` | `None` | `str(root_run_id)` generated by `langsmith.uuid7()` |
| `thread_id` | `str \| None` | `None` | Provided `thread_id` or fresh `str(langsmith.uuid7())` |
| `run_config` | `dict[str, Any]` | `{}` | `{"metadata": {"thread_id": thread_id}}` (omits `run_id` so LangGraph nests under the outer `ls.trace("bhookh.compare", run_id=root_run_id)` root without ID collision) |
| `record_outcome(result: ComparisonResult) -> None` | method | No-op | Appends post-run tags (`root_run.add_tags(...)`) and non-PII outcome metadata (`root_run.add_metadata(...)`) **in-memory** on the active `bhookh.compare` `RunTree` before `ls.trace` exits, emitting one background multipart patch with `dotted_order` and `address` (fault-isolated). |

### Web Streaming Extensions (`src/bhookh/web/models.py`)

#### `CompareRequest` (Extended)

| New Field | Type | Default | Constraints |
|---|---|---|---|
| `session_id` | `str \| None` | `None` | Whitespace-stripped; empty string normalized to `None`; max length 128 chars (`Field(default=None, max_length=128)`). Forwarded as `thread_id` to `comparison_tracing_context`. |

#### `CompareProgressEvent` (Extended)

| New Field | Type | Default | Constraints & Emission Rule |
|---|---|---|---|
| `trace_id` | `str \| None` | `None` | Populated with `handle.trace_id` (UUID string) **only** when `event == "result"` and tracing is enabled. Remains `None` on all `progress` frames, all `error` frames, and whenever tracing is disabled. |

*Domain purity invariant*: `ComparisonResult` (`src/bhookh/models/comparison.py`) is **unchanged** and never carries `trace_id`, keeping CLI `--json` and core domain schemas observability-agnostic.

---

## 5. User Result Feedback (`FeedbackSubmission`: `FeedbackRequest` / `FeedbackResponse`)

**Location**: `src/bhookh/web/models.py` (HTTP DTOs), `src/bhookh/web/app.py` (`POST /api/feedback`), `src/bhookh/observability/tracing.py` (`record_user_feedback`), `src/bhookh/web/static/app.js` (UI state).

### `FeedbackRequest` (Pydantic v2 `BaseModel`)

| Field | Python Type | Default | Validation Rules |
|---|---|---|---|
| `trace_id` | `UUID` | *(required)* | Must be a valid UUID string (rejects arbitrary/empty strings with HTTP `422`). |
| `score` | `Literal[0, 1]` | *(required)* | `1` = thumbs up (helpful), `0` = thumbs down (not helpful). Strict validation rejects booleans/out-of-range ints with HTTP `422`. |
| `comment` | `str \| None` | `None` | `Field(default=None, max_length=500)`. Trimmed in `@field_validator`; empty/whitespace-only string normalized to `None`; length > 500 rejected with HTTP `422`. Scrubbed with `redact_text()` before LangSmith export. |

### `FeedbackResponse` (Pydantic v2 `BaseModel`)

| Field | Python Type | Default | Description |
|---|---|---|---|
| `status` | `Literal["recorded"]` | `"recorded"` | Confirmation status discriminator. |
| `feedback_id` | `str` | *(required)* | Stringified UUID of the feedback record created via `client.create_feedback(...)`. |

### LangSmith Wire Mapping (`record_user_feedback`)

| `FeedbackRequest` Field | `Client.create_feedback` Argument | Value / Transformation |
|---|---|---|
| *(fixed)* | `key` | `"user_rating"` |
| `trace_id` | `trace_id` | `UUID` passed directly (maps to root comparison run) |
| `score` | `score` | `0` or `1` |
| `comment` | `comment` | `redact_text(comment)` if not `None`, else `None` |
| *(from `BhookhSettings`)* | `address` | `ls.agent_address(settings.langsmith_agent_id, settings.langsmith_agent_environment)` (required in `langsmith 0.18.0` to avoid locator warnings/errors and enable background multipart batching) |

### Web PWA Feedback UI State Transitions

```text
  [No result / Tracing OFF / trace_id == null]
                      │
                      ▼
                  [HIDDEN]  (#feedback-bar has class="hidden")
                      │
          SSE "result" with non-null trace_id
                      │
                      ▼
                   [IDLE]   (Thumbs up/down enabled; optional comment input <=500 chars)
                      │
         User selects thumb + submits
                      │
                      ▼
                [SUBMITTING] (Controls disabled; in-flight POST /api/feedback)
                      │
           ┌──────────┴──────────┐
           ▼                     ▼
      HTTP 200              HTTP 4xx/5xx or network error
           │                     │
           ▼                     ▼
      [SUBMITTED]             [ERROR]
  - Shows confirmation     - Shows subtle non-blocking inline error
    ("Thanks for your      - Comparison results remain 100% intact
     feedback!")           - Allows retry (returns to IDLE/SUBMITTING)
  - Locks duplicate
    submits for this
    trace_id
           │                     │
           └──────────┬──────────┘
                      │
          New comparison started
                      │
                      ▼
                  [HIDDEN]  (state.lastTraceId = null, state.feedbackSubmittedFor = null)
```
