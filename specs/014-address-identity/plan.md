# Implementation Plan: Address Identity & Per-Platform Selection

**Branch**: `address-identity` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

Replace bhookh's legacy single-string cross-platform address model with deterministic, native-ID-backed per-platform address identity across Swiggy Food and Zomato (Phase 1 read-only, clean break with zero backward-compatibility shims). Every `DeliveryLocation` gets a deterministic Option C short badge (`<slug>-<2-char-hash>` via `blake2s` + Crockford Base32, fallback `<sw|zm>-<4-char-hash>`, list-level collision widening to 4 chars, never list-order-dependent) and a platform-unique `display_name`. Resolution enforces strict precedence (`explicit platform ID/badge` > `explicit custom/CLI hint` > `in-query parsed_query.address_hint` > `platform default`), fails fast on stale explicit IDs without silent fallback, surfaces hint-fallback warnings on `ResolvedAddress`, and propagates structured `ambiguous_addresses` end-to-end so the Web PWA UI and CLI support independent per-platform selection and one-click ambiguity recovery.

## Technical Context

**Language/Version**: Python 3.12+ (backend/CLI) + Vanilla ES Modules JS / HTML5 / CSS3 (Web PWA UI)
**Primary Dependencies**: Pydantic v2, FastAPI / Uvicorn, LangGraph / LangChain, Official `mcp` SDK, Typer + Rich, Python stdlib `hashlib.blake2s` (zero new third-party dependencies)
**Storage**: Browser `localStorage` (`bhookh.selected_addresses.v2` — clean break, no v1 migration); no server-side address persistence (read-only live MCP fetch + in-memory status cache)
**Testing**: `pytest` (unit, contract, integration), `ruff check`, `ruff format --check`, `ty check`, `pydoclint src`
**Target Platform**: Linux / macOS local CLI + local FastAPI PWA server (`bhookh serve --port <port>`)
**Project Type**: Single Python `src/` package (`bhookh`) serving CLI + Web API + static Web PWA UI
**Performance Goals**: Deterministic in-memory badge computation and address resolution (<1 ms per address list); zero extra MCP network round-trips beyond existing `fetch_saved_addresses`
**Constraints**: Phase 1 strictly read-only (no order placement or address mutations); all monetary fields remain `Decimal`; no OAuth tokens or API keys logged or leaked in HTTP/SSE responses; offline-safe deterministic test suite isolated from `.env` and `~/.config/bhookh/tokens.json`
**Scale/Scope**: Single-user local app, typically 1–50 saved addresses per platform; touches 12 source files and 9 test files across 4 clean architectural slices

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Verification |
|-----------|--------|--------------|
| **I. Simplicity First (KISS & YAGNI)** | PASS | Clean break deletes legacy single-string shims (`resolved_address_label`, `_merge_address_label`, `CompareRequest.address`, v1 `localStorage` migration). Uses stdlib `hashlib.blake2s` with zero new dependencies. |
| **II. Explicit Over Implicit & Fail-Fast** | PASS | Native `(platform, address_id)` is the Single Source of Truth. Stale explicit IDs fail fast with reselection prompt instead of silently falling back; missing native IDs are flagged (`has_native_id=False`) and rejected for explicit MCP lookup; hint fallbacks always surface `ResolvedAddress.warning`. All boundaries validated via Pydantic v2 models. |
| **III. Strict Read-Only Safety & Secret Hygiene** | PASS | Zero mutation tools added; `fetch_saved_addresses` continues using `is_tool_allowed` deny-first filtering. No secrets/tokens exposed in `ResolvedAddress`, `DeliveryLocation`, SSE payloads, or CLI tables. All monetary values remain untouched `Decimal`. |
| **IV. Clean Layering & Modular Maintainability** | PASS | Core (`auth`, `models`, `mcp`, `agent`) stays UI-agnostic and never imports `cli/` or `web/`. Web API (`web/models.py`, `web/streaming.py`) and CLI (`cli/`) remain thin presentation/transport shells. `spec.md` stays strictly WHAT/WHY. |
| **V. Test-First (TDD) & Deterministic Testing** | PASS | `tasks.md` mandates Red–Green–Refactor tests before every implementation slice across unit, integration, and contract layers, fully offline-safe and deterministic. |
| **VI. Static Code Quality & Documentation** | PASS | Full Python 3.12+ type annotations (`ty check`), Google-style docstrings (`pydoclint src`), `ruff check` & `ruff format --check` enforced on every slice. |

*Post-Design Re-Check*: All Phase 1 artifacts (`data-model.md`, `contracts/web-api.md`, `contracts/cli-and-ui.md`, `quickstart.md`) preserve every gate above with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/014-address-identity/
├── spec.md                  # Feature requirements (WHAT & WHY)
├── plan.md                  # This implementation plan (HOW)
├── research.md              # Phase 0 design decisions & rationale
├── data-model.md            # Canonical Pydantic models, state schema, localStorage schema
├── quickstart.md            # End-to-end validation & verification guide
├── checklists/
│   └── requirements.md      # Spec quality validation checklist
├── contracts/
│   ├── web-api.md           # HTTP/SSE contract for /api/compare and /api/status
│   └── cli-and-ui.md        # CLI flags/chat commands and Web PWA DOM/UX contract
└── tasks.md                 # Dependency-ordered TDD task breakdown (speckit-tasks)
```

### Source Code (repository root)

```text
src/bhookh/
├── auth/
│   └── models.py            # DeliveryLocation (badge, has_native_id, compute_address_badge)
├── models/
│   └── comparison.py        # ResolvedAddress, ComparisonResult (resolved_addresses, ambiguous_addresses)
├── mcp/
│   └── addresses.py         # List-level uniqueness pass, has_native_id parsing, resolve_delivery_location
├── agent/
│   ├── state.py             # ComparatorState (clean break: per-platform IDs, ResolvedAddress, ambiguous lists)
│   ├── nodes.py             # PlatformWorkerOutput, platform_node precedence, _run_live_platform_worker, synthesize_node
│   └── graph.py             # run_comparison signature (swiggy_address_id, zomato_address_id, address_hint_override)
├── web/
│   ├── models.py            # PlatformAddressSelection, CompareRequest (addresses + address_hint)
│   ├── streaming.py         # stream_comparison forwarding per-platform IDs + hint into initial_state
│   └── static/
│       ├── index.html       # #address-sheet per-platform radio groups + Done footer, #clarification-card picker mount
│       ├── app.js           # v2 localStorage, ID-based highlighting, mutually clear modes, 2-platform results bar, ambiguity click-to-rerun
│       └── styles.css       # Badge pill, per-platform radio groups, warning chip, clickable ambiguity cards
└── cli/
    ├── auth_cmd.py          # bhookh addresses (JSON includes badge)
    ├── compare_cmd.py       # --swiggy-address, --zomato-address, /address swiggy|zomato|clear in chat
    └── render.py            # Badge column in render_saved_addresses, 2-platform ResolvedAddress + warnings in render_comparison_result

tests/
├── unit/
│   ├── test_mcp_addresses.py      # Badge algorithm, collision widening, unique display_name, resolve_delivery_location
│   ├── test_comparison_models.py  # ResolvedAddress, ComparisonResult clean break
│   ├── test_web_models.py         # PlatformAddressSelection, CompareRequest validation
│   └── test_web_streaming.py      # stream_comparison forwarding addresses + address_hint
├── integration/
│   └── test_comparator_graph.py   # Per-platform IDs, precedence, stale ID fail-fast, ambiguous_addresses, warnings
└── contract/
    ├── test_auth_cli.py           # bhookh addresses Badge column & JSON output
    ├── test_compare_cli.py        # --swiggy-address, --zomato-address, /address chat commands, Rich render
    ├── test_web_api.py            # POST /api/compare with addresses + address_hint, GET /api/status badge
    └── test_web_ui.py             # Static HTML/JS/CSS contracts for v2 storage, radio groups, ambiguity picker, no Align-both
```

**Structure Decision**: Retain bhookh's single-package `src/bhookh/` layout with strict layering (`auth`/`models`/`mcp`/`agent` -> `web`/`cli`). Parallel implementation workers can own non-overlapping slices cleanly once Foundational Core & MCP models land:
- **Worker Group A (Core/MCP + Agent)**: `src/bhookh/auth/models.py`, `src/bhookh/models/comparison.py`, `src/bhookh/mcp/addresses.py`, `src/bhookh/agent/{state,nodes,graph}.py` and their unit/integration tests.
- **Worker Group B (Web API + CLI)**: `src/bhookh/web/{models,streaming}.py`, `src/bhookh/cli/{auth_cmd,compare_cmd,render}.py` and their unit/contract tests.
- **Worker Group C (Web PWA UI)**: `src/bhookh/web/static/{index.html,app.js,styles.css}` and `tests/contract/test_web_ui.py`.

## Complexity Tracking

No Constitution violations. All design choices simplify existing code by removing racy reducers, string-matching heuristics, and legacy shims.
