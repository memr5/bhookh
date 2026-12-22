# Implementation Plan: Reconcile Cost Breakdown Math

**Branch**: `011-reconcile-cost-breakdown` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

## Summary

Fix the arithmetic mismatch in cross-platform comparison outputs (exemplified by the Burger King Crispy Veg Burger test where Zomato summed to `₹161.25` vs. `₹97.51` Final Payable and Swiggy summed to `₹101.98` vs. `₹102.00` with `₹26.98` bundled into `Taxes & GST`). Extend `LandedCostBreakdown` with explicit optional fields for combined/other charges, automatic non-coupon discounts/waivers, and signed rounding adjustments, plus deterministic `@computed_field` reconciliation math (`reconciliation_diff_inr` and `is_reconciled`). Update worker extraction prompts/tool overrides, CLI table rendering, and web UI receipt/key-edge logic so displayed rows always reconcile to `Final Payable`.

## Technical Context

**Language/Version**: Python 3.12+ (`uv`), Vanilla ES module JS for web UI

**Primary Dependencies**: Pydantic v2, Rich, Typer, LangGraph/LangChain (no new dependencies)

**Storage**: N/A (in-memory domain models & JSON/SSE responses)

**Testing**: `pytest` (unit, contract, integration)

**Target Platform**: Linux CLI + local browser PWA

**Project Type**: Single Python `src/` package with static web frontend under `src/bhookh/web/static/`

**Performance Goals**: Zero added network/LLM calls; negligible `Decimal` arithmetic overhead

**Constraints**: Exact `Decimal` INR arithmetic, strict backward compatibility for existing serialized fields, zero `innerHTML` in web UI

**Scale/Scope**: 4 production files (`comparison.py`, `nodes.py`, `tool_overrides.json`, `render.py`, `app.js` — 5 files total) + unit/contract tests

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Simplicity First**: PASS — minimal additive fields on existing `LandedCostBreakdown`, zero new dependencies, no speculative abstractions.
- **II. Explicit Over Implicit & Fail-Fast**: PASS — single source of truth via deterministic `reconciliation_diff_inr` computed field; unexplained discrepancies surfaced explicitly instead of silently masked.
- **III. Strict Read-Only Safety & Secret Hygiene**: PASS — no tool policy or auth changes; all monetary values use `Decimal`.
- **IV. Clean Layering & Modular Maintainability**: PASS — model logic stays in `src/bhookh/models/`, presentation stays in `src/bhookh/cli/render.py` and `src/bhookh/web/static/app.js`.
- **V. Test-First (TDD) & Deterministic Testing**: PASS — failing unit and contract tests written before production edits.
- **VI. Static Code Quality & Documentation Discipline**: PASS — full type annotations, Google-style docstrings, passes `ruff`, `ty`, and `pydoclint`.

*Post-design re-check*: All gates PASS with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/011-reconcile-cost-breakdown/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/
│   └── requirements.md
├── contracts/
│   └── cost-breakdown-reconciliation.md
└── tasks.md
```

### Source Code (affected files)

```text
src/bhookh/
├── models/comparison.py          # LandedCostBreakdown fields + computed reconciliation math
├── agent/nodes.py                # Swiggy & Zomato prompt guidance for waivers/other charges/rounding
├── mcp/tool_overrides.json       # Concise cart tool description guidance
├── cli/render.py                 # Conditional adjustment rows + unexplained discrepancy note
└── web/static/app.js             # Receipt sheet reconciliation rows + net key-edge calculation

tests/
├── unit/test_comparison_models.py
├── contract/test_compare_cli.py
└── contract/test_web_ui.py
```

**Structure Decision**: Existing single-package `src/` layout; no new modules required.

## Complexity Tracking

No constitution violations; no extra complexity tracking entries required.
