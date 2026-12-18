# Implementation Plan: Cart Links in Final Comparison

**Branch**: `005-comparison-cart-links` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

**Note**: This plan was generated via `/speckit-plan` following the `bhookh` Constitution (`v1.0.0`).

## Summary

Surface validated direct cart/checkout links for Swiggy Food and Zomato inside the final comparison output (both human-readable Rich terminal output and `--json` structured output) so users can jump straight to their preferred app and place the order manually without leaving Phase 1's strict read-only boundary.

Technical approach:
1. Extend `PlatformQuote` in `src/bhookh/models/comparison.py` with an optional `cart_url: str | None = None` field validated at the Pydantic model boundary via a platform-specific URL allowlist (`validate_platform_cart_url`) and cleared whenever `status != PlatformQuoteStatus.AVAILABLE`.
2. Update `_PLATFORM_WORKER_SYSTEM_PROMPT` in `src/bhookh/agent/nodes.py` to capture any cart/checkout URL returned by allowed MCP cart tools into `cart_url` while strictly forbidding URL fabrication (`null` when absent).
3. Render a per-restaurant **Cart Links (Manual Checkout)** section beneath each comparison table in `src/bhookh/cli/render.py` using Rich OSC-8 clickable links alongside visible full raw URLs, with explicit handling for partial carts, missing links, and unavailable platforms.
4. Rely on existing `ComparisonResult.model_dump(mode="json")` in `src/bhookh/cli/compare_cmd.py` for zero-extra-plumbing `--json` parity.

## Technical Context

**Language/Version**: Python 3.12+ (managed with `uv`)
**Primary Dependencies**: Pydantic v2, Rich, Typer, LangGraph, LangChain, `mcp` SDK (no new dependencies)
**Storage**: N/A (in-memory comparison result; no persistent state changes)
**Testing**: `pytest` (unit, integration, and CLI contract tests), `ruff`, `ty check`, `pydoclint`
**Target Platform**: Linux / macOS terminal CLI (`bhookh compare` and `bhookh chat`)
**Project Type**: Single Python CLI package (`src/bhookh/` layout)
**Performance Goals**: Zero additional network/MCP round-trips; URL validation and rendering add negligible (<1ms) overhead
**Constraints**: Strict Phase 1 read-only safety (no changes to `src/bhookh/mcp/policy.py`); no fabricated or untrusted URLs; terminal compatibility with both OSC-8 and non-OSC-8 terminals
**Scale/Scope**: Touches 3 production modules (`models/comparison.py`, `agent/nodes.py`, `cli/render.py`) and 3 existing test suites (`tests/unit/test_comparison_models.py`, `tests/integration/test_comparator_graph.py`, `tests/contract/test_compare_cli.py`)

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-verified after Phase 1 design.*

| Principle | Gate Status | Assessment |
|-----------|-------------|------------|
| **I. Simplicity First (KISS & YAGNI)** | PASS | Minimal additive change: one optional field + validator on `PlatformQuote`, one prompt instruction in `nodes.py`, one rendering helper in `render.py`. Zero new dependencies, zero speculative fallback URL guessing. |
| **II. Explicit Over Implicit & Fail-Fast** | PASS | Single Source of Truth for platform URL allowlists in `validate_platform_cart_url`, enforced at the Pydantic v2 `PlatformQuote` boundary ("Parse, Don't Validate"). |
| **III. Strict Read-Only Safety & Secret Hygiene** | PASS | `src/bhookh/mcp/policy.py` is untouched; checkout/order/payment tools remain deterministically blocked. Unsafe URL schemes (`javascript:`, `file:`, `data:`, `http:`) and non-platform hosts are rejected. |
| **IV. Clean Layering & Modular Maintainability** | PASS | `models/` and `agent/` remain UI-agnostic with zero imports from `cli/`. Rich formatting stays isolated in `cli/render.py`; `--json` output stays driven by `ComparisonResult.model_dump(mode="json")`. |
| **V. Test-First (TDD) & Deterministic Testing** | PASS | All changes follow Red–Green–Refactor with fast, offline-safe unit, integration, and CLI contract tests covering both happy paths and fault/edge cases. |
| **VI. Static Code Quality & Documentation Discipline** | PASS | Full Python 3.12+ type annotations, Google-style docstrings verified by `pydoclint`, and compliance with `ruff check`, `ruff format --check`, and `ty check`. |

**Post-Design Re-Check**: All Phase 1 artifacts (`research.md`, `data-model.md`, `contracts/comparison-output.md`, `quickstart.md`) adhere strictly to all six principles with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/005-comparison-cart-links/
├── spec.md                           # Feature specification
├── plan.md                           # This implementation plan
├── research.md                       # Phase 0 research & design decisions
├── data-model.md                     # Phase 1 entity & validation rules
├── quickstart.md                     # Phase 1 validation & smoke-test guide
├── checklists/
│   └── requirements.md               # Spec quality checklist
└── contracts/
    └── comparison-output.md          # Phase 1 CLI JSON, Rich terminal & prompt contracts
```

### Source Code (repository root)

```text
src/bhookh/
├── models/
│   └── comparison.py                 # Add PlatformQuote.cart_url + validate_platform_cart_url()
├── agent/
│   └── nodes.py                      # Update _PLATFORM_WORKER_SYSTEM_PROMPT to capture cart_url
└── cli/
    └── render.py                     # Render per-restaurant Cart Links block below each table

tests/
├── unit/
│   └── test_comparison_models.py     # Unit tests for cart_url validation & status clearing
├── integration/
│   └── test_comparator_graph.py      # Integration tests for cart_url propagation across flows
└── contract/
    └── test_compare_cli.py           # CLI contract tests for Rich & --json cart link output
```

**Structure Decision**: Reuse the existing single-package `src/bhookh/` layered architecture (`models` → `agent` → `cli`) and corresponding `tests/{unit,integration,contract}/` suites. No new packages, modules, or third-party dependencies are needed.

## Complexity Tracking

> No Constitution Check violations; no complexity justifications required.
