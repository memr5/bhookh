# Implementation Plan: Reduce Token Usage

**Branch**: `010-reduce-token-usage` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

## Summary

Reduce token consumption by ≥60% (baseline: `121,248` tokens, `11` LLM calls, Swiggy HTTP 429 on `"I want BMT from Subway"`) using drift-safe changes that preserve live MCP parameter schemas and existing read-only safety guarantees:

1. **Packaged JSON tool overrides** (`src/bhookh/mcp/tool_overrides.json` + Pydantic loader `src/bhookh/mcp/overrides.py`): concise description overrides and worker-only tool exclusions without vendoring `inputSchema` or modifying `src/bhookh/mcp/policy.py`.
2. **History compaction & stage-scoped tool binding** (`src/bhookh/agent/middleware.py`): idiomatic `langchain 1.7.0` `AgentMiddleware.awrap_model_call` rewriting superseded `ToolMessage` payloads into compact stubs (only on the outgoing model request, preserving state and tool-call pairings) and exposing only stage-relevant live tools (`[]` at final quote synthesis).
3. **Retry, rate-limit, prompt, and schema trims** (`src/bhookh/mcp/client.py`, `src/bhookh/agent/nodes.py`): strip Swiggy coupon UUID suffixes in the interceptor, retain a per-worker `CartSnapshot` so late `get_food_cart` failures/429s preserve the obtained quote, split static platform-specific prompts (removing dynamic address interpolation), compact user JSON payloads, bind slim output schemas (`SinglePlatformQuoteOutput` / `CravingCandidatesOutput`), and pass `temperature=0` in `build_default_model()`.

## Technical Context

**Language/Version**: Python 3.12+ (managed with `uv`)

**Primary Dependencies**: `langchain>=1.7.0` (installed `1.7.0`), `langgraph>=1.3.4` (installed `1.3.4`), `langchain-google-genai` (installed `4.6.0`), `langchain-mcp-adapters` (installed `0.3.2`), `pydantic>=2.10.0`, `mcp>=1.9.0` (no new dependencies)

**Storage**: Static packaged JSON config (`src/bhookh/mcp/tool_overrides.json`); no database/persistence changes

**Testing**: `pytest` + `pytest-asyncio` (offline, deterministic), plus `ruff check`, `ruff format --check`, `ty check`, `pydoclint src`

**Target Platform**: Linux / cross-platform CLI & web backend (`src/bhookh`)

**Project Type**: Single Python `src/` package (`hatchling` wheel includes `src/bhookh`)

**Performance Goals**: ≥60% token reduction on `"I want BMT from Subway"` (`121,248` → `~30,000–48,000`), Swiggy tool defs `24,314` → `≤14,000` chars, Zomato `10,703` → `≤8,500` chars, ≤9 LLM calls

**Constraints**: Zero control over external Swiggy/Zomato MCP servers; strict read-only safety policy untouched; exact `Decimal` monetary arithmetic preserved; zero regressions on existing tests

**Scale/Scope**: Single-query food price comparison across Swiggy Food and Zomato (both `specific_dish`/`multi_item_meal` and `craving_discovery`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|---|---|---|
| **I. Simplicity First** | PASS | Reuses `langchain 1.7.0` `AgentMiddleware.awrap_model_call` and Pydantic v2; no custom graph loop, no new dependencies, no macro API client. |
| **II. Explicit Over Implicit & Fail-Fast** | PASS | `ToolOverridesConfig` uses `extra="forbid"` and fails fast on missing/malformed JSON. Targeted drift fallbacks (unknown tools keep live descriptions; empty stage tool match falls back to all live tools; late `get_food_cart` failure uses captured cart snapshot) are documented in Complexity Tracking below. |
| **III. Strict Read-Only Safety & Secret Hygiene** | PASS | `src/bhookh/mcp/policy.py` remains the sole deny-first gate and runs *before* worker exclusions; no tokens/keys logged or saved. `Decimal` unchanged. |
| **IV. Clean Layering & Modular Maintainability** | PASS | All changes stay inside `src/bhookh/mcp/` and `src/bhookh/agent/`; no imports from `cli/`; overrides separated cleanly into `tool_overrides.json` + `overrides.py`; middleware isolated in `agent/middleware.py`. |
| **V. Test-First (TDD) & Deterministic Testing** | PASS | Every new behavior has targeted offline unit/integration tests written before implementation. |
| **VI. Static Code Quality & Documentation** | PASS | Full Python 3.12+ annotations (`ty check`), Google-style docstrings (`pydoclint`), `ruff` clean. |

*Post-Design Re-Check*: **PASS** — all Phase 1 artifacts (`research.md`, `data-model.md`, `contracts/*`, `quickstart.md`) satisfy all six principles with zero unjustified violations.

## Project Structure

### Documentation (this feature)

```text
specs/010-reduce-token-usage/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── tool-overrides-schema.md
│   └── middleware-and-interceptor.md
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
src/bhookh/
├── mcp/
│   ├── tool_overrides.json   # NEW: packaged JSON exclusions & concise description overrides
│   ├── overrides.py          # NEW: Pydantic v2 loader & validator (ToolOverridesConfig)
│   ├── client.py             # EDIT: worker override application, coupon UUID strip, CartSnapshot
│   └── policy.py             # UNCHANGED (deny-first safety boundary preserved)
└── agent/
    ├── middleware.py         # NEW: TokenReductionMiddleware (compaction + stage-scoped tools)
    └── nodes.py              # EDIT: static platform prompts, compact user payload, slim output schemas, temperature=0

tests/
├── unit/
│   ├── test_mcp_overrides.py       # NEW: config validation, packaging, fail-fast tests
│   ├── test_mcp_client.py          # EDIT: overrides, drift fallback, UUID strip, 429 snapshot tests
│   └── test_agent_middleware.py    # NEW: stage transitions, compaction, tool-pair safety, craving mode
└── integration/
    └── test_comparator_graph.py    # EDIT: compact payload, slim output mapping, static prompt checks
```

**Structure Decision**: Single-package `src/` layout matching existing repository conventions. New cohesive modules (`mcp/overrides.py`, `mcp/tool_overrides.json`, `agent/middleware.py`) avoid bloating `mcp/client.py` and `agent/nodes.py`.

## Complexity Tracking

| Intentional Fallback | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Live-description fallback for unlisted tools (`mcp/client.py`) | External MCPs may add new allowed tools without notice (FR-003, SC-006). | Failing on unlisted tool names would break whenever Swiggy/Zomato ship a new tool. |
| Empty-stage tool fallback (`agent/middleware.py`) | If an external MCP renames every tool in a lookup stage, binding `tools=[]` prematurely would deadlock the agent. | Hardcoded strict stage lists would fail catastrophically on upstream renames. |
| Late `get_food_cart` failure → `CartSnapshot` fallback (`mcp/client.py`) | Observed live HTTP 429 on `get_food_cart` after `apply_food_coupon` already returned valid ₹213 pricing (FR-012). | Propagating the 429 discards an already-computed live Swiggy quote. |
| Non-matching coupon UUID regex passthrough (`mcp/client.py`) | Upstream Swiggy text format may drop `(code: <uuid>)` without notice (FR-010). | Raising on missing UUID suffix would break coupon lookup if Swiggy fixes their formatting. |
