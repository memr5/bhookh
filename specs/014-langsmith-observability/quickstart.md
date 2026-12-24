# Quickstart Validation Guide: LangSmith Tracing & Observability (`014-langsmith-observability`)

This guide validates end-to-end LangSmith tracing, PII/secret redaction, multi-turn session threads, fail-fast configuration, offline test isolation, and Web PWA result feedback across CLI `compare`, interactive `chat`, and Web PWA `serve`.

- Interface & redaction contracts: [contracts/observability-api.md](./contracts/observability-api.md)
- Web SSE & feedback HTTP/UI contract: [contracts/web-feedback-api.md](./contracts/web-feedback-api.md)
- Entity definitions & state transitions: [data-model.md](./data-model.md)

---

## Prerequisites

- Python 3.12+ with development dependencies installed:
  ```bash
  uv sync --extra dev
  ```
- **For live validation scenarios only (Step 4)**:
  - A LangSmith account in the **APAC** region (UI: `https://apac.smith.langchain.com`; default API endpoint: `https://apac.api.smith.langchain.com`) and a personal/workspace LangSmith API key.
  - One-time setup in the LangSmith UI: create agent **`bhookh`** with environments **`local`** and **`production`**.
  - Valid LLM API key (e.g. `GOOGLE_API_KEY`) and authenticated Swiggy Food / Zomato MCP sessions (`bhookh auth status`).

---

## 1. Local `.env` Configuration

Tracing is **disabled by default**. To enable live APAC tracing for local development, add the following to your gitignored `.env` file (see `.env.example` and [contracts/observability-api.md](./contracts/observability-api.md#1-configuration-contract-srcbhookhconfigpy)):

```dotenv
# Opt-in LangSmith tracing (default: false)
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_...

# APAC region default (override for US: https://api.smith.langchain.com or EU: https://eu.api.smith.langchain.com)
LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com

# LangSmith Agent Addressing (default agent: bhookh, environment: local; use production for prod)
LANGSMITH_AGENT_ID=bhookh
LANGSMITH_AGENT_ENVIRONMENT=local

# Optional: required only for org-scoped API keys spanning multiple workspaces
# LANGSMITH_WORKSPACE_ID=

# Optional privacy escape hatch (default: false — full I/O with automatic PII/secret redaction)
# Note: LANGSMITH_HIDE_OUTPUTS=true strips provider usage_metadata and disables automatic token/cost rollups.
# LANGSMITH_HIDE_INPUTS=false
# LANGSMITH_HIDE_OUTPUTS=false
```

> **Important**: Do **not** set legacy `LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, or `LANGCHAIN_SESSION` while `LANGSMITH_TRACING=true`. `bhookh` routes traces exclusively via Agent Addressing and fails fast if legacy project variables are present.

---

## 2. Offline Quality Gates & Test Isolation Verification

Run all five mandatory quality gates from the worktree root:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

**Verify strict offline test isolation** (even with tracing forced on in the shell):

```bash
LANGSMITH_TRACING=true LANGSMITH_API_KEY=lsv2_pt_dummy LANGSMITH_PROJECT=legacy uv run pytest
```

**Expected outcomes**:
- All tests and static checks pass with zero errors and zero outbound requests to LangSmith.
- Automated tests verify:
  1. Default-off zero-telemetry behavior across CLI `compare`, `chat`, and Web PWA `serve`.
  2. `BhookhSettings` fail-fast validation rules (missing key, blank/invalid agent ID, unsupported environment, malformed endpoint, and legacy project conflict) vs. silent ignore when `LANGSMITH_TRACING=false`.
  3. Explicit `langsmith.tracing_context` propagation across `ainvoke`, `astream`, parallel fan-out nodes, nested `create_agent()` tool runs, and helper spans with zero `os.environ` mutation and uniform `langsmith.uuid7()` `trace_id`.
  4. Bounded `flush_tracing(timeout=5.0)` behavior and fault isolation during simulated LangSmith outages.
  5. Redaction vs. non-PII preservation matrix (including escaped JSON secrets, extended `AIza` keys, Indian phones/emails/addresses/PINs/coords, and `hide_inputs`/`hide_outputs` mode).
  6. Web SSE `trace_id` propagation, concurrent request isolation, `POST /api/feedback` (`200`/`422`/`503`/`502`), comment redaction, and UI visibility/state behavior.

---

## 3. Fail-Fast Misconfiguration Checks (Offline CLI)

Verify misconfigurations fail immediately before running any comparison:

```bash
# 1. Missing API key
LANGSMITH_TRACING=true LANGSMITH_API_KEY="" uv run bhookh compare "masala dosa"

# 2. Blank agent ID
LANGSMITH_TRACING=true LANGSMITH_API_KEY=lsv2_pt_test LANGSMITH_AGENT_ID="" uv run bhookh compare "masala dosa"

# 3. Unsupported environment
LANGSMITH_TRACING=true LANGSMITH_API_KEY=lsv2_pt_test LANGSMITH_AGENT_ENVIRONMENT=invalid uv run bhookh compare "masala dosa"

# 4. Malformed endpoint
LANGSMITH_TRACING=true LANGSMITH_API_KEY=lsv2_pt_test LANGSMITH_ENDPOINT=not-a-url uv run bhookh compare "masala dosa"

# 5. Conflicting legacy project variable
LANGSMITH_TRACING=true LANGSMITH_API_KEY=lsv2_pt_test LANGSMITH_PROJECT=old-proj uv run bhookh compare "masala dosa"
```

**Expected outcome**: Each command exits non-zero immediately with a clear, actionable configuration error message and never prints `LANGSMITH_API_KEY`. Setting `LANGSMITH_TRACING=false` with those same leftover variables executes normally without error.

---

## 4. Live End-to-End Verification Scenarios (APAC `bhookh` / `local`)

With valid `.env` credentials (`LANGSMITH_TRACING=true`, `LANGSMITH_AGENT_ID=bhookh`, `LANGSMITH_AGENT_ENVIRONMENT=local`):

### Scenario A — Single-Shot CLI `compare` & `--json` Cleanliness

```bash
uv run bhookh compare "Chicken Biryani from Meghana Foods"
uv run bhookh compare "Chicken Biryani from Meghana Foods" --json | uv run python -m json.tool > /dev/null
```

**Expected outcome**:
- Both commands exit cleanly after flushing traces (`timeout=5.0` max); `--json` stdout parses as valid `ComparisonResult` JSON with zero tracing noise or `trace_id` field leakage.
- In LangSmith APAC under agent **`bhookh`** (`local`), each run appears as a single root trace named **`bhookh.compare`** containing nested `parse_query`, parallel `swiggy_node` and `zomato_node` (with LLM calls, client-side MCP tool calls, and `bhookh.resolve_delivery_location`), and `synthesize` (with `bhookh.compute_winner_and_savings`).
- Root trace carries tags (`entrypoint:cli`, `env:local`, `model:...`, `intent:...`, `platform:swiggy`, `platform:zomato`), non-PII metadata (`app_version`, `address_label` without street details, `winner`, exact string `savings_inr`, per-platform statuses), and LLM token usage / latency metrics.

### Scenario B — Multi-Turn Interactive `chat` Thread Grouping

```bash
uv run bhookh chat
```

1. Send a comparison query (e.g. `Veg biryani under 400`).
2. Send a follow-up query or clarification in the same session.
3. Exit via `/exit`.

**Expected outcome**:
- Process flushes traces cleanly before exit.
- In LangSmith **Threads**, all turns from that REPL session group under one shared `thread_id` tagged `entrypoint:chat`.

### Scenario C — Web PWA `serve`, Per-Tab Sessions & Thumbs Feedback

```bash
uv run bhookh serve --port 8001
```

1. Open `http://127.0.0.1:8001` in **Tab 1** and run two comparisons.
   - Verify both traces share one `thread_id` tagged `entrypoint:web`.
   - Verify the compact feedback bar (`"Was this comparison helpful?"`) renders above the disclaimer once results arrive.
   - Click Thumbs Up (or Thumbs Down), enter a comment containing synthetic PII (e.g. `Great match, call +91 98765 43210 or test@example.com`), and submit.
   - Verify `"Thanks for your feedback!"` confirmation appears, duplicate submission is locked, and in LangSmith the exact comparison trace shows `user_rating` (`1` or `0`) with `[PHONE_REDACTED]` and `[EMAIL_REDACTED]` in the comment.
2. Open `http://127.0.0.1:8001` in **Tab 2** and run a comparison concurrently.
   - Verify Tab 2 produces a distinct `thread_id` with zero cross-tab contamination.
3. Restart `bhookh serve` with `LANGSMITH_TRACING=false`:
   - Verify the feedback bar is completely hidden after a comparison.
   - Verify direct `POST /api/feedback` returns HTTP `503 Service Unavailable`.

### Scenario D — Privacy Redaction & Full-Hide Escape Hatch

1. Inspect any live trace from Scenarios A–C in LangSmith:
   - Confirm zero OAuth tokens, `Bearer` headers, `GOOGLE_API_KEY`, `LANGSMITH_API_KEY`, phone numbers, emails, or flat/house/street/PIN lines appear in inputs, outputs, errors, or metadata.
   - Confirm delivery labels (`Home`/`Work`), restaurant names, dish names, coupon codes, and itemized INR prices remain readable.
2. Re-run Scenario A with `LANGSMITH_HIDE_INPUTS=true LANGSMITH_HIDE_OUTPUTS=true`:
   - Confirm trace hierarchy, timings, tags, and non-PII metadata are still captured while all run `inputs` and `outputs` are empty (`{}`).
   - Confirm any simulated error strings remain redacted via the attached anonymizer.
