# Feature Specification: LangSmith Tracing & Observability

**Feature Branch**: `014-langsmith-observability`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Add tracing and observability to bhookh using LangSmith across CLI compare, interactive chat, and Web PWA serve (Phases 1–3) with APAC default region, full I/O with pattern-based PII/secret redaction by default plus hide-all-I/O escape hatch, agent addressing for bhookh (local/production), offline-safe test isolation, and Web PWA thumbs up/down feedback linked to traces."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Opt-In End-to-End Comparison Tracing Across All Entrypoints (Priority: P1)

As a `bhookh` user and maintainer debugging real food price comparisons, I want opt-in end-to-end LangSmith tracing across single-shot CLI comparisons (`compare`), interactive `chat` sessions, and the Web PWA (`serve`)—defaulting to the APAC region and routed to my `bhookh` agent environment (`local` or `production`)—so I can inspect the full lifecycle of every comparison from query parsing through parallel Swiggy Food and Zomato lookups to final synthesis without breaking normal usage when tracing is off or LangSmith is temporarily unavailable.

**Why this priority**: Without reliable, opt-in end-to-end tracing across all three entrypoints, misconfiguration fail-fast checks, and CLI exit flushing, operators have zero visibility into why real comparisons fail (such as addon rejections, rate limits, auth expiry, or mismatched cost lines).

**Independent Test**: Run a comparison through each entrypoint (CLI `compare`, interactive `chat`, and Web PWA `serve`) with tracing disabled (verifying zero observability calls and identical results) and then with tracing enabled using only the documented configuration examples against a captured observability sink (verifying APAC default endpoint, configurable alternate region, agent `bhookh` + environment routing, full nested run hierarchy, bounded CLI flush before exit, concurrent Web PWA isolation, fail-fast errors on misconfiguration or conflicting legacy project settings, and graceful product continuity when observability transport fails).

**Acceptance Scenarios**:

1. **Given** tracing is not enabled (default configuration), **When** the user runs a comparison via CLI `compare`, interactive `chat`, or Web PWA `serve`, **Then** the comparison completes normally with zero outbound requests to LangSmith and no observable behavior change.
2. **Given** tracing is enabled with a valid API key and local `.env` or shell configuration, **When** no custom region endpoint or environment is specified, **Then** traces default to LangSmith's APAC region endpoint and route to agent identifier `bhookh` in the `local` environment (while honoring explicit overrides to other regions such as US/EU or other standard environments such as `production`, `development`, or `staging`).
3. **Given** tracing is enabled, **When** a comparison executes via CLI `compare`, interactive `chat`, or Web PWA `serve`, **Then** LangSmith receives a single hierarchical trace showing query parsing, parallel Swiggy Food and Zomato platform lookups (including model calls and client-side tool calls), and final synthesis, and short-lived CLI processes flush pending traces before exiting so completed traces are not dropped.
4. **Given** tracing is enabled with a missing API key, a blank agent identifier, an unsupported environment name, a malformed region endpoint, or a conflicting legacy project setting set alongside agent addressing, **When** the user starts a comparison or server command, **Then** the system fails fast before running the comparison with a clear, actionable configuration error rather than silently dropping traces.
5. **Given** tracing is enabled while LangSmith is unreachable, slow, or returning transport errors, **When** a comparison runs in the CLI or Web PWA, **Then** the price comparison still returns accurate results to the user without crashing or hanging indefinitely during exit flush.
6. **Given** two Web PWA comparisons execute concurrently from separate browser tabs, **When** both comparisons complete, **Then** each produces an isolated trace with its own context and metadata without cross-request contamination.

---

### User Story 2 - Privacy-Safe Redaction & Secret Hygiene by Default (Priority: P1)

As a `bhookh` user tracing live comparisons on my personal Swiggy Food and Zomato accounts, I want sensitive personal information and credentials automatically redacted before trace data leaves my machine—with an opt-in option to hide all inputs and outputs—and I want automated tests to stay completely offline-safe, so I can safely debug real comparisons without leaking home addresses, phone numbers, emails, OAuth tokens, or API keys.

**Why this priority**: Platform responses contain real delivery addresses and contact details, and `bhookh` handles real OAuth tokens and LLM API keys. Enforcing secret hygiene and PII redaction before tracing is ever turned on against live accounts is non-negotiable.

**Independent Test**: Pass representative payloads containing Indian phone numbers, email addresses, OAuth access/refresh tokens, authorization codes, `Bearer` headers, API keys, and full residential delivery addresses (alongside delivery labels like `Home`/`Work`, restaurant names, dish names, coupon codes, and INR totals) through the tracing pipeline; verify all sensitive values are masked while non-PII debugging fields remain intact. Repeat with the hide-all-inputs/outputs option enabled and verify zero input/output payloads are exported. Run the automated test suite while tracing is enabled in local `.env` and shell variables and verify zero outbound telemetry occurs.

**Acceptance Scenarios**:

1. **Given** tracing is enabled with default privacy settings, **When** a comparison processes platform data or error messages containing Indian phone numbers, email addresses, OAuth/refresh tokens, authorization codes, `Bearer` credentials, or LLM/observability API keys, **Then** all such sensitive values are redacted before export to LangSmith.
2. **Given** tracing is enabled with default privacy settings and a platform returns saved delivery addresses, **When** trace data is exported, **Then** detailed residential address lines (flat/house/door/floor numbers, building/society names, street lines, and postal codes) are redacted while non-PII delivery labels (such as `Home` or `Work`), restaurant names, menu item names, variants, coupon codes, and itemized INR prices remain readable for debugging.
3. **Given** the user activates the opt-in hide-all-inputs/outputs escape hatch, **When** a traced comparison runs, **Then** trace timing, hierarchy, tags, non-PII metadata, and token counts are still recorded while all raw prompt, tool input, and tool output payloads are omitted.
4. **Given** an observability API key is configured, **When** the application runs normally, prints errors, or serves Web PWA responses, **Then** the observability API key never appears in terminal output, logs, browser responses, or exported traces.
5. **Given** a developer has tracing enabled in their local `.env` file or active shell session, **When** the automated test suite runs, **Then** tracing is forced off and zero external observability network requests are attempted.

---

### User Story 3 - Searchable Trace Enrichment, Session Threads & Cost Visibility (Priority: P2)

As a `bhookh` maintainer investigating performance, token consumption, and comparison quality, I want every trace enriched with meaningful operation names, searchable tags and non-PII outcome metadata, grouped multi-turn conversation threads, and token/cost visibility so I can quickly filter problematic runs, track multi-step chats, and compare latency and cost across models, platforms, and entrypoints.

**Why this priority**: Baseline traces show raw execution trees, but filtering by entrypoint, model, intent, platform, or error status—and grouping multi-turn conversations—turns raw traces into an actionable debugging and cost-optimization tool.

**Independent Test**: Execute (a) a single-shot CLI comparison, (b) a multi-turn interactive `chat` session with 2+ turns, and (c) multiple Web PWA comparisons within one browser tab and across a second browser tab, capturing exported trace records. Verify operation names on root, stage, and key helper spans; verify searchable tags (entrypoint, model identifier, query intent, and queried platforms) and non-PII metadata (application version, model identifier, resolved delivery address label, query intent, winner, exact decimal savings string, and per-platform quote statuses); verify shared thread identifiers across all turns and child runs of a `chat` session and per-tab session identifiers in the Web PWA; and verify token usage counts and latencies are recorded on model runs.

**Acceptance Scenarios**:

1. **Given** tracing is enabled, **When** a comparison runs, **Then** the root trace and child stages carry clear, consistent names identifying the top-level comparison, query parsing, Swiggy Food lookup, Zomato lookup, final synthesis, and key deterministic helpers (such as address resolution and winner/savings calculation).
2. **Given** tracing is enabled, **When** a comparison finishes (whether both platforms succeed, one fails, or clarification/refusal occurs), **Then** the root trace is tagged with entrypoint (`cli`, `chat`, or `web`), model identifier, query intent, and queried platform(s) (`swiggy`, `zomato`), and carries structured non-PII metadata including application version, model, resolved delivery address label only (never full address), query intent, winner and exact decimal savings string (when comparable), and each platform's final quote status.
3. **Given** tracing is enabled and a user holds a multi-turn interactive `chat` session, **When** the user sends multiple consecutive queries or follow-up clarifications in that session, **Then** all turns and their child operations share a single session thread identifier so they group together as one thread in LangSmith.
4. **Given** tracing is enabled and a user runs multiple comparisons in the Web PWA, **When** comparisons come from the same browser tab, **Then** they share one per-tab session identifier, whereas comparisons in a different browser tab use a distinct session identifier.
5. **Given** tracing is enabled and model calls execute during query parsing and platform lookups, **When** the trace is inspected in LangSmith, **Then** model runs include reported token counts (input, output, and cached/total where provided) and latencies so cost and latency can be analyzed per platform, model, and entrypoint.

---

### User Story 4 - Web PWA Comparison Result Feedback Linked to Traces (Priority: P3)

As a `bhookh` user reviewing price comparisons in the Web PWA, I want to give quick thumbs up or thumbs down feedback (with an optional short comment) on a comparison result so good and bad comparisons are tagged directly on their LangSmith trace for later review—without getting in the way when tracing is off.

**Why this priority**: Capturing lightweight human judgment directly on live comparisons makes it dramatically faster to find inaccurate matches, missed coupons, or great results in LangSmith, while remaining cleanly separable from the core tracing MVP.

**Independent Test**: Run a comparison in the Web PWA with tracing enabled and verify a trace identifier is associated with the result and thumbs up/down + optional comment controls appear; submit thumbs up and thumbs down (with and without a comment) and verify feedback is recorded against the matching trace identifier with UI confirmation. Test error handling when feedback submission fails (confirming comparison results remain intact and usable), test length validation and redaction on comments, and repeat with tracing disabled to verify feedback controls are cleanly hidden and direct submission is rejected safely.

**Acceptance Scenarios**:

1. **Given** tracing is enabled and a Web PWA comparison completes with an associated trace identifier, **When** results render, **Then** a non-intrusive thumbs up / thumbs down control with an optional short comment input is available for that comparison result.
2. **Given** the user clicks thumbs up or thumbs down (optionally entering a short comment within the length limit), **When** they submit feedback, **Then** the feedback rating and redacted optional comment are submitted to LangSmith linked to that exact comparison's trace identifier, and the UI displays clear confirmation while preventing accidental duplicate submissions.
3. **Given** the user submits feedback while LangSmith is temporarily unavailable or slow, **When** the feedback request fails or times out, **Then** the comparison results remain completely visible and interactive and a subtle, non-blocking error notice is displayed.
4. **Given** tracing is disabled, or a comparison outcome has no associated trace identifier, **When** the Web PWA renders the result, **Then** feedback controls are cleanly hidden so the user never encounters non-functional buttons.
5. **Given** tracing is disabled and a client attempts to submit feedback directly, **When** the server receives the request, **Then** it declines the request cleanly with a clear status indicating feedback is unavailable rather than failing unexpectedly.

---

### Edge Cases

- **Tracing disabled with incomplete or leftover tracing settings**: When tracing is off (the default), missing API keys, incomplete tracing fields, or leftover legacy project settings are ignored cleanly so normal CLI and Web PWA usage is never blocked.
- **Missing or incomplete configuration when tracing is enabled**: Enabling tracing without an API key, with an empty/whitespace agent identifier, with an environment outside `{local, development, staging, production}`, or with a malformed region endpoint fails fast before any comparison begins with a clear, actionable message.
- **Conflicting legacy project configuration**: If both agent addressing and a legacy project name are configured simultaneously (via `.env` or shell environment) while tracing is enabled, the system fails fast with an explicit explanation instead of allowing LangSmith to silently drop traces.
- **Observability outage or slow network during CLI exit**: If LangSmith is unreachable or slow when a CLI command finishes, flushing waits up to a bounded timeout and exits cleanly without corrupting terminal output (including machine-readable JSON output) or hanging the terminal.
- **Interrupted or failed comparisons**: Comparisons that end in partial platform failure (such as platform rate limiting, closed restaurant, or expired sign-in), an ambiguous query needing clarification, or a Phase 1 read-only order refusal still close and flush their trace cleanly with accurate status/error metadata.
- **Mixed PII and non-PII in a single payload**: A payload containing both a user's full street/flat address and contact number alongside the label `Home`, a restaurant name, dish names, and INR totals masks only the PII/secret portions while keeping the debugging fields intact.
- **Secrets in nested data or exception text**: Credentials, tokens, or API keys appearing inside nested tool inputs/outputs, URL query parameters, or error messages are masked before export.
- **Escape hatch enabled alongside default redaction**: Enabling the hide-all-inputs/outputs option suppresses all raw input/output bodies regardless of redaction rules while still preserving trace structure, timings, tags, non-PII metadata, and token metrics.
- **Web PWA feedback validation and edge states**: Submitting thumbs up/down with an empty comment succeeds; comments exceeding the maximum character limit (500 characters) are rejected with inline guidance; comments containing sensitive patterns (such as phone numbers, emails, or tokens) are redacted prior to submission; starting a new comparison resets the feedback control for the new result.
- **Automated tests on configured developer workstations**: Running automated tests when tracing is enabled in local `.env` or shell variables forces tracing off so tests remain deterministic and offline-safe.
- **Exact decimal representation in metadata**: Monetary savings recorded in trace metadata are represented as exact decimal strings (never floating-point numbers) so trace records match displayed INR values with zero rounding drift.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST keep LangSmith tracing disabled by default; when disabled, the system MUST perform zero outbound observability network calls and MUST NOT alter existing CLI or Web PWA behavior.
- **FR-002**: System MUST load tracing configuration consistently from both the local environment configuration file (`.env`) and shell environment variables using the application's single configuration precedence rule, without silently ignoring `.env` values.
- **FR-003**: System MUST default to LangSmith's APAC region endpoint when tracing is enabled and MUST allow explicit configuration of alternate LangSmith region endpoints (such as US or EU).
- **FR-004**: System MUST route traces using LangSmith agent addressing with an agent identifier defaulting to `bhookh` (configurable, non-empty) and a target environment from LangSmith's standard environment set (`local`, `development`, `staging`, `production`), defaulting to `local` (with `local` and `production` documented as primary operational environments), plus optional workspace scoping when required by multi-workspace API keys.
- **FR-005**: System MUST validate tracing configuration eagerly when tracing is enabled and fail fast with a clear, actionable error message if the API key is missing/blank, the agent identifier is blank, the environment is invalid, the region endpoint URL is malformed, or a conflicting legacy project setting is present alongside agent addressing.
- **FR-006**: When tracing is enabled, the system MUST produce one complete hierarchical root trace per comparison across all three entrypoints—single-shot CLI `compare`, interactive `chat` session, and Web PWA `serve`—capturing query parsing, parallel Swiggy Food and Zomato platform lookups (including model calls and client-side tool calls), and final synthesis, without attempting to trace external Swiggy or Zomato servers directly.
- **FR-007**: Short-lived CLI commands (`compare` and exiting `chat` sessions) MUST flush pending trace submissions before process exit within a bounded wait period so traces are reliably delivered without hanging indefinitely or corrupting terminal output (including machine-readable JSON output).
- **FR-008**: System MUST isolate runtime observability failures (such as network outages, timeouts, or remote service rejections) so they never crash, block indefinitely, or alter food price comparison outcomes, and MUST isolate concurrent Web PWA comparison traces so contexts, tags, and session identifiers never leak across requests.
- **FR-009**: System MUST assign clear, consistent operation names to the root comparison trace, major workflow stages (query parsing, Swiggy Food lookup, Zomato lookup, final synthesis), and key deterministic helpers (such as delivery address resolution and winner/savings calculation).
- **FR-010**: System MUST attach searchable tags to every comparison trace for entrypoint (`cli`, `chat`, `web`), model identifier, detected query intent, and queried platform(s) (`swiggy`, `zomato`).
- **FR-011**: System MUST attach structured, non-PII metadata to every comparison trace including application version, model identifier, resolved delivery address label only (never detailed street/flat address), query intent, comparison outcome (winner and exact decimal savings as a string when comparable), and per-platform quote status.
- **FR-012**: System MUST group multi-turn interactive `chat` sessions under a shared unique session thread identifier propagated across all turns and child runs, and MUST group Web PWA comparisons initiated from the same browser tab under a shared per-tab session identifier (distinct across tabs).
- **FR-013**: System MUST record model token usage counts (input, output, and cached/total tokens as reported by the provider) and operation latencies on traced model runs so latency, token usage, and cost can be analyzed in LangSmith by platform, model, and entrypoint.
- **FR-014**: When tracing is enabled under default privacy settings, the system MUST export full trace inputs and outputs only after automated pattern-based redaction removes sensitive PII and secrets: Indian phone numbers, email addresses, OAuth access/refresh tokens, authorization codes, `Bearer` credentials, authorization credentials/headers, LLM/observability API keys, and detailed residential delivery address lines (flat/house/door/floor, building/society, street, and postal/PIN details).
- **FR-015**: Default redaction MUST preserve non-PII debugging information—including delivery address labels (such as `Home` or `Work`), restaurant names, menu items, variants/addons, quantities, itemized INR amounts, coupon codes, and non-secret diagnostic messages.
- **FR-016**: System MUST provide an explicit opt-in privacy escape hatch that suppresses all trace input and output payloads while continuing to record trace structure, latencies, tags, non-PII metadata, and token metrics.
- **FR-017**: System MUST protect the observability API key as a secret—never logging it, printing it to terminal output, exposing it in Web PWA responses/markup, or sending it inside trace payloads—and MUST preserve all existing Phase 1 read-only safety guarantees unchanged.
- **FR-018**: System MUST enforce strict offline-safe test isolation so automated test runs always force tracing disabled and perform zero outbound observability requests regardless of local `.env` or shell environment configuration.
- **FR-019**: When tracing is enabled and a Web PWA comparison yields a trace identifier, the Web PWA MUST provide a non-intrusive thumbs up / thumbs down control with an optional short comment (capped at 500 characters) that submits user feedback to LangSmith linked to that comparison's trace identifier, shows clear submission confirmation, and prevents accidental duplicate submissions.
- **FR-020**: Web PWA feedback submission MUST be non-blocking and fault-tolerant (preserving displayed comparison results if submission fails), MUST apply sensitive-pattern redaction to optional comments prior to export, and MUST cleanly hide feedback controls (and reject direct feedback requests cleanly) whenever tracing is disabled or a comparison has no trace identifier.
- **FR-021**: Project configuration examples and user documentation MUST clearly explain how to enable tracing, configure APAC or alternate regions, set up agent `bhookh` with `local` and `production` environments, avoid conflicting legacy project settings, and use the full input/output hiding escape hatch.

### Key Entities

- **Observability Configuration**: User-controlled settings governing whether tracing is active, the protected LangSmith API key, target region endpoint (defaulting to APAC), optional workspace identifier, agent identifier (defaulting to `bhookh`), target environment (`local`, `development`, `staging`, `production`, defaulting to `local`), conflict validation against legacy project settings, and the hide-all-inputs/outputs privacy switch.
- **Comparison Trace**: Hierarchical observability record representing a single food price comparison end-to-end, identified by a unique trace identifier and composed of named child runs (query parsing, parallel Swiggy Food and Zomato lookups, model calls, client-side tool calls, synthesis, and key helpers), latencies, token usage metrics, searchable tags, and non-PII outcome metadata.
- **Session Thread**: Correlation identifier grouping related comparison traces—one unique thread per interactive `chat` session and one per-tab session identifier in the Web PWA—propagated to all child operations within those traces.
- **Redaction Policy**: Outbound privacy filter applied to trace payloads and feedback comments prior to transmission, defining sensitive PII/secret patterns to mask, non-PII comparison fields to keep readable, and an optional full input/output suppression mode.
- **User Result Feedback**: Lightweight user rating attached to a Web PWA comparison outcome, consisting of the associated trace identifier, a positive (thumbs up) or negative (thumbs down) score, and an optional short redacted comment.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With tracing disabled (default), 100% of CLI `compare`, interactive `chat`, and Web PWA `serve` operations execute with zero outbound observability requests and zero regressions in existing comparison results or machine-readable CLI outputs.
- **SC-002**: With tracing enabled, 100% of completed comparisons across CLI `compare`, interactive `chat`, and Web PWA `serve` are recorded in LangSmith under agent `bhookh` and the configured environment (`local` or `production`) with full nested visibility (query parsing, parallel platform lookups, client-side tool calls, and synthesis) and zero dropped traces on normal CLI exit.
- **SC-003**: 100% of misconfigured or conflicting tracing setups (missing API key, blank agent identifier, unsupported environment, malformed endpoint, or conflicting legacy project setting) fail fast before executing a comparison with an actionable error message, eliminating silent trace loss.
- **SC-004**: Across representative test payloads containing Indian phone numbers, email addresses, OAuth/Bearer tokens, API keys, and full residential delivery addresses, 100% of sensitive PII and secret items are redacted before export while 100% of non-PII debugging fields (delivery address labels like `Home`/`Work`, restaurant names, dish names, coupon codes, and itemized INR prices) remain intact under default settings.
- **SC-005**: When the hide-all-inputs/outputs escape hatch is enabled, 0% of raw prompt or tool input/output bodies are exported while 100% of trace hierarchy, latencies, tags, non-PII metadata, and token usage metrics remain captured.
- **SC-006**: 100% of traced comparisons carry complete entrypoint, model, intent, and platform tags plus non-PII outcome metadata; multi-turn interactive `chat` sessions group 100% of turns and child runs under one shared thread identifier; and concurrent Web PWA tabs maintain 100% isolation between per-tab session identifiers.
- **SC-007**: In the Web PWA with tracing enabled, users can submit a thumbs up or thumbs down rating in 1–2 interactions (with optional comment up to 500 characters) and see clear feedback confirmation within 2 seconds, with 100% of accepted ratings linked to the exact comparison trace; when tracing is disabled or unavailable, 0 broken feedback controls appear and simulated observability outages cause 0 failed food price comparisons.
- **SC-008**: 100% of automated test suite runs complete offline with zero external observability network requests even when tracing is enabled in the developer's local `.env` or shell environment.

## Assumptions

- **One-time LangSmith workspace setup**: Users opting into tracing create a LangSmith account, generate an API key for their chosen region (APAC by default), and create the `bhookh` agent with `local` and `production` environments once in the LangSmith UI, storing credentials only in their local gitignored `.env` file or shell environment.
- **Explicit non-goals (out of scope)**:
  - Self-hosted LangSmith deployments
  - OpenTelemetry export
  - LangGraph Platform deployment
  - Direct tracing of external Swiggy Food or Zomato MCP servers (only `bhookh`'s client-side tool invocations and responses are traced)
  - Automated dashboard, saved filter, and alert provisioning (deferred to Phase 4)
  - Automated evaluation suites, datasets, online/offline evaluators, and trace sampling policies (deferred to Phase 5)
- **Cost calculation**: Estimated monetary cost per trace is derived in LangSmith from the model token usage reported on LLM runs; if a newly released model lacks default pricing in LangSmith, users configure custom model pricing in their LangSmith workspace rather than maintaining pricing tables inside `bhookh`.
- **Single-user Web PWA feedback**: Consistent with the single-user local Web PWA design, feedback submission requires no additional authentication flow, and per-tab session identifiers are generated ephemerally in the browser tab without server-side user storage.
- **Redaction boundaries**: Pattern-based redaction covers standard Indian phone formats, email addresses, OAuth/Bearer/API-key secrets, and residential delivery address details; users who require zero payload export for unusually formatted personal text can enable the full input/output hiding escape hatch.
- **Read-only safety invariant**: Observability and Web PWA feedback add zero order-placement, checkout, payment, or delivery-account mutation capabilities.
