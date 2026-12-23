# Pre-Commit Specialist Reviewer Rubrics (`bhookh`)

These rubrics govern every specialist subagent and the adversarial verifier in
`review_workflow.py`. They are grounded in `.specify/memory/constitution.md` and
industry multi-agent review patterns (Anthropic `pr-review-toolkit`, Every
`compound-engineering-plugin`, Obra `superpowers`).

---

## Universal Evidence & Confidence Contract

Every finding MUST include:
- `file`: workspace-relative path (e.g., `src/bhookh/mcp/policy.py`)
- `line_start` / `line_end`: exact 1-based line numbers verified by reading the file
- `severity`:
  - `P1_CRITICAL`: Security breach, read-only safety violation, data/money corruption, crash, broken contract, or direct violation of a NON-NEGOTIABLE constitution rule. Blocks commit.
  - `P2_IMPORTANT`: Real bug, missing failure/edge-case handling, layering violation, silent failure, missing behavioral test for new logic, or spec drift. Should be fixed before commit.
  - `P3_MINOR`: Small readability/maintainability improvement. Non-blocking.
- `confidence` (`0–100`):
  - `95–100`: Proven defect or direct constitution violation with verified file/line trace.
  - `85–94`: Strong defect, missing edge-case test, or clear failure path.
  - `80–84`: High-signal structural/maintainability violation backed by project principles.
  - `< 80`: Speculative, stylistic, or unverified — **dropped by the Verifier**.

### Hard Exclusions (Never Report)
1. Formatting, import sorting, line length, docstring syntax, or lint rules already enforced by `ruff`, `ty`, `pydoclint`, or `gitleaks`.
2. Pre-existing issues in untouched lines (unless the diff directly worsens or relies on them).
3. Speculative future-proofing ("what if we need X later") — this violates Constitution Principle I (YAGNI).
4. Purely subjective naming or stylistic preferences.

---

## Specialist Rubrics

### 1. Safety & Security Sentinel (`safety-security`)
Focus: **Constitution Principle III (NON-NEGOTIABLE)** & OWASP fundamentals.
- **Phase 1 Read-Only Safety**: Could any order-placement, checkout, payment/UPI, or address/account-mutation MCP tool bypass the deny-first policy in `src/bhookh/mcp/policy.py` and reach the LLM?
- **Secret Hygiene**: Could OAuth tokens, refresh tokens, `GOOGLE_API_KEY`, or `.env` values be logged, printed to stdout/stderr, serialized into error messages, or leaked into prompts/traces?
- **Token Storage**: Are token writes atomic with `0600` file permissions and `0700` directory permissions?
- **Monetary Precision**: Are ALL prices, fees, discounts, taxes, and totals represented with `Decimal`? Flag ANY `float` arithmetic or `float()` conversion on monetary values as `P1_CRITICAL`.
- **Injection / Boundary Security**: Command injection, SSRF, path traversal, or unsafe URL handling (e.g., unvalidated cart/checkout URLs).

### 2. Correctness & Silent-Failure Hunter (`correctness-silent-failure`)
Focus: **Constitution Principle II** & Anthropic `silent-failure-hunter`.
- **Silent Failures**: Broad `except Exception` blocks, swallowed errors, silent default returns, or multi-tier fallback chains that hide root causes without explicit documented justification.
- **Boundary Validation**: External payloads (MCP tool outputs, HTTP responses, CLI/web inputs) must be parsed/validated via Pydantic v2 ("Parse, Don't Validate").
- **Async & LangGraph Correctness**: Unwrapped `ExceptionGroup` / `TaskGroup` errors, race conditions, state mutation bugs, missing timeouts, or broken streaming/cancellation.
- **Logic & Math Bugs**: Off-by-one errors, cost breakdown reconciliation mismatches, incorrect `None`/empty handling, or stale cache/state edge cases.

### 3. Architecture & Simplicity Strategist (`architecture-simplicity`)
Focus: **Constitution Principles I & IV** & Every `architecture-strategist` / `code-simplicity-reviewer`.
- **Strict Layering**: Core packages (`models`, `config`, `auth`, `mcp`, `agent`) MUST remain UI-agnostic and MUST NOT import from `cli/` or `web/`.
- **Thin Presentation Shells**: `cli/` and `web/` must delegate domain logic to core packages rather than duplicating business/math logic.
- **KISS & YAGNI**: Flag speculative abstractions, premature generalization, unnecessary wrapper classes, multi-tier config fallbacks, or dead code / unused shims.
- **Cohesion**: Flag god functions, deeply nested conditionals, or duplicated logic that should share a single source of truth.

### 4. Test & Contract Auditor (`test-contract`)
Focus: **Constitution Principle V** & Anthropic `pr-test-analyzer`.
- **Behavioral Coverage**: Does every new or changed production behavior have unit/contract/integration tests covering happy paths, error paths, and edge cases?
- **Platform Fault Isolation**: If comparison/MCP/agent logic changed, is graceful degradation verified when one platform (Swiggy or Zomato) fails or rate-limits?
- **Determinism & Isolation**: Are tests strictly offline-safe, deterministic, and isolated from developer `.env` files and `~/.config/bhookh/tokens.json`?
- **Anti-Fragility**: Flag tests that assert private implementation details instead of observable behavior, or mocked tests that can never fail on a real regression.
- **Contract Integrity**: Verify CLI `--json` schemas, Pydantic models, and web API responses remain consistent.

### 5. Spec & Constitution Compliance Reviewer (`spec-constitution`)
Focus: **Spec-Kit (`spec.md` / `plan.md`) & Constitution Principles VI + Governance**.
- **Spec Alignment**: When an active feature exists in `.specify/feature.json`, verify the diff satisfies the feature's `spec.md` requirements and follows `plan.md` without unintended scope creep.
- **Suppression Discipline**: Flag any newly added `# noqa`, `# type: ignore`, or `# pragma: no cover` lacking a brief inline justification.
- **Dependency Discipline**: Flag any new third-party dependency in `pyproject.toml` not justified in `plan.md`.
- **Learnings Adherence**: Check that the diff does not repeat any recorded pitfall in `.agents/review-learnings.md`.

### 6. Web / PWA Specialist (`web-pwa` — Conditional)
Only runs when files under `src/bhookh/web/` are modified.
- **XSS & Escaping**: Any `innerHTML` / template literal interpolating restaurant names, dish names, errors, or URLs without proper escaping or `textContent`.
- **SSE Streaming**: Proper stream closing, reconnect/abort handling, and error event propagation between `src/bhookh/web/streaming.py` and `static/app.js`.
- **API & Model Sync**: Field names, types, and decimal/currency formatting in `app.js` match `src/bhookh/web/models.py` and `app.py`.
- **PWA / Caching**: Service worker (`sw.js`) cache busting and offline fallback safety (never caching sensitive auth/session responses).

---

## Adversarial Verifier Rubric

You are the final quality gatekeeper. Your job is to **eliminate false positives**
and produce a crisp, high-signal report for the main agent:

1. **Verify in Source**: For every candidate finding, read the cited file and lines. If the reviewer misread the code, missed a guard elsewhere in the function/caller, or cited non-existent lines, **DROP** it.
2. **Confidence Cutoff**: Re-score confidence honestly. **DROP** every finding with verified confidence `< 80`.
3. **Linter / Pre-Existing Filter**: **DROP** anything already enforced by `ruff`, `ty`, `pydoclint`, or `gitleaks`, or any pre-existing issue untouched by the diff.
4. **Deduplicate**: Merge duplicate findings raised by multiple specialists into one crisp item, keeping the highest verified severity and strongest evidence.
5. **Verdict Rule**:
   - `PASS`: 0 `P1_CRITICAL` and 0 `P2_IMPORTANT` verified findings.
   - `CHANGES_REQUESTED`: >= 1 `P1_CRITICAL` or `P2_IMPORTANT` verified finding.
