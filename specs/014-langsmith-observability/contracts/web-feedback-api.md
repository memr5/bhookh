# Web PWA Tracing & Feedback HTTP/SSE/UI Contract

**Feature**: `014-langsmith-observability`
**Extends**: [specs/007-price-comparison-pwa/contracts/http-api.md](../../007-price-comparison-pwa/contracts/http-api.md)
**Base URL**: `http://127.0.0.1:8000` (default; configurable via `bhookh serve --host --port`)
**Cache Policy**: Every `/api/*` response (including `POST /api/feedback`) carries `Cache-Control: no-store` via `_ApiNoStoreMiddleware`, and `POST` requests bypass the Service Worker (`src/bhookh/web/static/sw.js`).
**Security Invariant**: Zero LangSmith API keys, OAuth tokens, refresh tokens, client secrets, or internal trace URLs/stack traces are ever returned in any HTTP response body, header, SSE frame, or HTML/JS asset (`FR-017`).

---

## 1. `POST /api/compare` Extensions

### 1.1 Request Schema Extension (`CompareRequest` in `src/bhookh/web/models.py`)

Adds one optional backward-compatible field to `CompareRequest`:

| Field | Type | Default | Validation & Semantics |
|---|---|---|---|
| `session_id` | `str \| None` | `None` | Trimmed; empty/whitespace normalized to `None`; `max_length=128` (`Field(default=None, max_length=128)`). Forwarded to `comparison_tracing_context(..., thread_id=request.session_id)` so comparisons from the same browser tab group under one LangSmith thread (`FR-012`). When omitted, the server generates a per-request `str(langsmith.uuid7())`. |

Example request body (`application/json`, preserving `CompareRequest`'s `extra="forbid"` contract and per-platform `addresses` / `address_hint` fields from `014-address-identity`):

```json
{
  "query": "Chicken Biryani from Meghana Foods",
  "addresses": {
    "swiggy": "shantiniketan-4k",
    "zomato": "shantiniketan-9m"
  },
  "address_hint": null,
  "prior_context": null,
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "filters": {
    "dietary": "any",
    "max_budget_inr": null,
    "fast_delivery": false
  }
}
```

Existing clients omitting `session_id` continue to validate and stream identically.

### 1.2 SSE `CompareProgressEvent` Extension (`src/bhookh/web/models.py`)

Adds one optional field to `CompareProgressEvent`:

| Field | Type | Default | Semantics |
|---|---|---|---|
| `trace_id` | `str \| None` | `None` | Stringified root comparison trace UUID (`str(langsmith.uuid7())`). Populated **only** on the terminal `event == "result"` frame when LangSmith tracing is enabled and a trace was recorded; `null` on all `progress` and `error` frames, and `null` on `result` frames whenever tracing is disabled or no trace was created. |

> **Layering invariant (Constitution Principle IV)**: `trace_id` lives exclusively on `CompareProgressEvent`, **never** on the core `ComparisonResult` domain model (`src/bhookh/models/comparison.py`) or CLI `--json` output.

Example terminal SSE frame with **tracing enabled**:

```text
event: result
data: {"event":"result","stage":"completed","message":"Comparison ready.","platform":null,"platform_status":null,"result":{...ComparisonResult JSON...},"trace_id":"0194b8c4-7f2a-7c10-9e42-4d8a7b6c1e20","retryable":false}
```

Example terminal SSE frame with **tracing disabled** (or no trace associated):

```text
event: result
data: {"event":"result","stage":"completed","message":"Comparison ready.","platform":null,"platform_status":null,"result":{...ComparisonResult JSON...},"trace_id":null,"retryable":false}
```

### 1.3 Concurrency & Lifecycle Guarantees

- Each `POST /api/compare` SSE stream creates its own `comparison_tracing_context(...)` scope; concurrent browser tabs never leak `trace_id`, `thread_id`, tags, or metadata across streams (`FR-008`).
- Client disconnect mid-stream tears down the async generator cleanly without `ContextVar.reset` errors.
- `create_web_app(...)` registers a Starlette ASGI `lifespan` shutdown hook calling `await asyncio.to_thread(flush_tracing, timeout=5.0)` to drain pending traces and queued feedback batches on server shutdown.

---

## 2. `POST /api/feedback` HTTP Contract (`src/bhookh/web/app.py`)

Records lightweight thumbs up / thumbs down user judgment (with an optional short comment) directly against a completed comparison's LangSmith trace (`FR-019`, `FR-020`).

### 2.1 Request Schema (`FeedbackRequest` in `src/bhookh/web/models.py`)

`Content-Type: application/json`

| Field | Type | Required | Constraints |
|---|---|---|---|
| `trace_id` | `UUID` | Yes | Strict UUID validation (Pydantic v2 `UUID`). Rejects blank or non-UUID strings with `422`. |
| `score` | `Literal[0, 1]` | Yes | `1` = thumbs up (helpful), `0` = thumbs down (not helpful). Rejects booleans/out-of-range values with `422`. |
| `comment` | `str \| None` | No (`None`) | Leading/trailing whitespace trimmed; empty/whitespace-only normalized to `None`; maximum length **500 characters** after trimming (rejects `> 500` chars with `422`). |

Example request:

```json
{
  "trace_id": "0194b8c4-7f2a-7c10-9e42-4d8a7b6c1e20",
  "score": 1,
  "comment": "Exact Swiggy coupon matched my live cart!"
}
```

### 2.2 Response Schema (`FeedbackResponse` in `src/bhookh/web/models.py`)

**`200 OK`** (`Content-Type: application/json`, `Cache-Control: no-store`):

| Field | Type | Value |
|---|---|---|
| `status` | `Literal["recorded"]` | `"recorded"` |
| `feedback_id` | `str` | Feedback record identifier returned by `langsmith.Client.create_feedback(...)`. |

Example response:

```json
{
  "status": "recorded",
  "feedback_id": "0194b8c5-1102-7a00-8b1e-9c2d3e4f5a60"
}
```

### 2.3 HTTP Status Codes & Error Contract

| Status Code | Condition | Response Body |
|---|---|---|
| `200 OK` | Feedback accepted and queued/submitted to LangSmith. | `{"status": "recorded", "feedback_id": "<uuid>"}` |
| `422 Unprocessable Entity` | Malformed JSON body, invalid `trace_id` UUID, `score` not in `{0, 1}`, or `comment` exceeding 500 characters. | Matches `POST /api/compare`: `{"detail": "Invalid JSON request body."}` or `{"detail": [<Pydantic v2 error objects without URLs>]}` |
| `503 Service Unavailable` | LangSmith tracing is disabled (`LANGSMITH_TRACING=false`). | `{"detail": "Feedback recording is unavailable because LangSmith tracing is disabled."}` |
| `502 Bad Gateway` | Upstream LangSmith network/timeout/API failure while recording feedback. | `{"detail": "Could not record feedback right now. Please try again later."}` *(strictly sanitized; never includes API keys, raw headers, or stack traces)* |

### 2.4 Server-Side Processing & Redaction Guarantees

1. **Disabled guard**: If `settings.langsmith_tracing` is `False`, the handler immediately returns `503` without instantiating a LangSmith client or making any network call.
2. **Comment redaction**: Before calling LangSmith, `record_user_feedback` passes non-empty `comment` through `redact_text(comment)` (see [observability-api.md](./observability-api.md#21-bhookhobservabilityanonymizer)) because `langsmith.Client.create_feedback` does **not** invoke `client._anonymizer`.
3. **Non-blocking event loop & addressing**: The handler executes `await asyncio.to_thread(record_user_feedback, settings, trace_id=req.trace_id, score=req.score, comment=req.comment)`, which invokes:
   ```python
   client.create_feedback(
       key="user_rating",
       score=score,
       comment=clean_comment,
       trace_id=trace_id,
       address=build_agent_address(settings),
   )
   ```
   - `address=` is mandatory alongside `trace_id=` in `langsmith 0.18.0` to prevent `_check_feedback_session_id` warnings and SmithDB errors.
   - `trace_id=` activates LangSmith's non-blocking multipart batch pipeline when supported by the server, keeping endpoint latency low and resilient to eventual consistency.

---

## 3. Web PWA UI Behavior Contract (`src/bhookh/web/static/`)

### 3.1 Per-Tab Session Identifier (`app.js`)

- On module load, `app.js` reads or initializes a per-tab UUID in `sessionStorage` under key `bhookh_tab_session_id` using `crypto.randomUUID()` (with a safe in-memory fallback if `sessionStorage` is unavailable).
- Every `POST /api/compare` request includes `session_id` from this per-tab identifier.
- Comparisons within the same tab share one `session_id` (`thread_id`); opening a second browser tab creates an independent `session_id` (`FR-012`).

### 3.2 Feedback Control Visibility & Placement (`index.html`, `styles.css`, `app.js`)

- Rendered as a compact, accessible `#feedback-bar` element directly above `#disclaimer-box` (below `#results-section`, cleanly separated from `#resolved-address-bar` and `#address-mismatch-banner`).
- **Visibility invariant**:
  - **Hidden** (`class="hidden"`) whenever `state.lastTraceId === null` — including when tracing is disabled, during idle/loading/error states, or when a `result` event carries `trace_id: null` (`FR-020`).
  - **Visible** only after a `result` event delivers a non-empty `trace_id`.

### 3.3 Interaction States & One-Click / Two-Click UX (`FR-019`, `FR-020`)

| UI State | Trigger | Visible Behavior |
|---|---|---|
| `hidden` | Initial load, tracing disabled, new comparison started, or `error` event | Feedback bar hidden; `state.lastTraceId = null`, `state.feedbackSubmittedFor = null`. |
| `idle` | SSE `result` event with non-null `trace_id` | Shows prompt (`"Was this comparison helpful?"`), accessible Thumbs Up (`score: 1`) and Thumbs Down (`score: 0`) buttons, an optional single-line comment input (`maxlength="500"` with inline length validation if exceeded), and a Submit action so users can rate in 1–2 interactions. |
| `submitting` | User submits rating (with or without comment) | Disables rating/submit controls immediately to prevent duplicate submissions while `POST /api/feedback` is in flight. |
| `submitted` | `POST /api/feedback` returns `200 OK` | Records `state.feedbackSubmittedFor = state.lastTraceId`, displays clear confirmation (`"Thanks for your feedback!"`), and keeps duplicate submissions disabled for the current `trace_id`. |
| `error` | Network failure, timeout, or non-2xx HTTP status | Keeps **100% of comparison results, bill breakdown drawers, sorting controls, and cart links intact and interactive**; displays a subtle non-blocking toast / inline error notice and re-enables controls so the user may retry. |

### 3.4 Reset & Service Worker Caching (`sw.js`)

- Starting any new comparison (or clarification follow-up) immediately clears `state.lastTraceId`, resets `state.feedbackSubmittedFor = null`, clears any draft comment, and hides the feedback bar until the new `result` frame arrives.
- Bump `CACHE_NAME` in `src/bhookh/web/static/sw.js` from `"bhookh-shell-v5"` to `"bhookh-shell-v6"` so installed PWAs cleanly invalidate cached static assets and load the updated feedback UI.
- `sw.js` already bypasses all non-`GET` requests (`if (request.method !== "GET") return;`), ensuring `POST /api/feedback` always hits the local Starlette server directly.
