# Tasks: Reconcile Cost Breakdown Math

**Input**: Design documents from `specs/011-reconcile-cost-breakdown/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/cost-breakdown-reconciliation.md`

**Tests**: Required per Constitution Principle V (strict Red–Green–Refactor TDD).

**Organization**: Tasks are grouped by user story so each increment can be verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`US1`, `US2`, `US3`, `US4`)

---

## Phase 1: Foundational Domain Model (TDD)

**Purpose**: Extend `LandedCostBreakdown` with reconciliation fields and deterministic math used by all stories.

- [X] T001 Write failing unit tests in `tests/unit/test_comparison_models.py` covering defaults, quantization, sign/non-negative constraints, blank label normalization, Burger King Zomato waiver reconciliation, Swiggy bundled-charges + rounding reconciliation, and residual unexplained discrepancy detection per `data-model.md` (`LandedCostBreakdown.other_charges_inr`, `LandedCostBreakdown.other_discount_inr`, `LandedCostBreakdown.other_discount_label`, `LandedCostBreakdown.rounding_adjustment_inr`, `LandedCostBreakdown.reconciliation_diff_inr`, `LandedCostBreakdown.is_reconciled`).
- [X] T002 Verify new unit tests in `tests/unit/test_comparison_models.py` fail before production edits (`uv run pytest tests/unit/test_comparison_models.py`).
- [X] T003 Implement additive fields, validators, and computed reconciliation properties (`other_charges_inr`, `other_discount_inr`, `other_discount_label`, `rounding_adjustment_inr`, `reconciliation_diff_inr`, `is_reconciled`) on `LandedCostBreakdown` in `src/bhookh/models/comparison.py` per `data-model.md`.
- [X] T004 Verify `tests/unit/test_comparison_models.py` passes (`uv run pytest tests/unit/test_comparison_models.py`).

**Checkpoint**: `LandedCostBreakdown` deterministically reconciles all cost components and exposes `reconciliation_diff_inr` / `is_reconciled` in JSON.

---

## Phase 2: User Story 1 & User Story 2 — Accurate Extraction Prompts & Tool Guidance (Priority: P1) 🎯 MVP

**Goal**: Prevent workers from omitting automatic waivers/discounts, stuffing bundled charges into `taxes_gst_inr`, or dropping bill rounding.

**Independent Test**: Prompt text and tool overrides instruct both Swiggy and Zomato workers to separate pure GST from combined charges, capture waivers/discounts without double-counting, and record signed rounding adjustments.

- [X] T005 [P] [US1] Update `_SWIGGY_SYSTEM_PROMPT` and `_ZOMATO_SYSTEM_PROMPT` in `src/bhookh/agent/nodes.py` to instruct workers on `other_charges_inr`, `other_discount_inr`, `other_discount_label`, and `rounding_adjustment_inr` per `data-model.md` and `research.md`.
- [X] T006 [P] [US2] Update `get_food_cart` and `create_cart` descriptions in `src/bhookh/mcp/tool_overrides.json` with concise guidance separating pure GST, combined/other charges, waivers/discounts, and rounding.

**Checkpoint**: Worker extraction rules align with the reconciled `LandedCostBreakdown` contract.

---

## Phase 3: User Story 1 & User Story 3 — CLI Reconciliation Table & Notice (Priority: P1/P2)

**Goal**: Display conditional `Other Charges`, `Discount / Waiver`, `Rounding`, and `Unexplained Adj.` rows plus a transparent discrepancy note in Rich CLI output and expose computed fields in `--json`.

**Independent Test**: `tests/contract/test_compare_cli.py` confirms Burger King Swiggy/Zomato rows sum visibly to Final Payable, clean bills hide zero-value adjustment rows, residual discrepancies emit a warning note, and `--json` exposes the new fields.

- [X] T007 [P] [US3] Write failing CLI contract tests in `tests/contract/test_compare_cli.py` for non-zero `Other Charges`, `Discount / Waiver`, `Rounding`, `Unexplained Adj.` notice, clean-bill suppression of zero rows, and JSON serialization of reconciliation fields per `contracts/cost-breakdown-reconciliation.md`.
- [X] T008 [US3] Update `_render_single_comparison` and add concise formatting helpers in `src/bhookh/cli/render.py` to render conditional adjustment rows and the unexplained-discrepancy notice per `contracts/cost-breakdown-reconciliation.md`.

**Checkpoint**: Terminal comparison tables and `--json` output satisfy `sum(displayed rows) == Final Payable`.

---

## Phase 4: User Story 3 & User Story 4 — Web Receipt Sheet & Net Key-Edge Summary (Priority: P2)

**Goal**: Ensure the web UI receipt sheet displays exact `Other charges`, `Discount / Waiver`, `Rounding`, and `Unexplained adjustment` rows and that `buildKeyEdgeText` accounts for net discounts, other charges, and rounding.

**Independent Test**: `tests/contract/test_web_ui.py` passes with updated receipt labels and security invariants intact (no `innerHTML`).

- [X] T009 [P] [US4] Add/update contract assertions in `tests/contract/test_web_ui.py` verifying receipt reconciliation rows (`Other charges`, `Discount / Waiver`, `Rounding`, `Unexplained adjustment`) and net key-edge fields in `src/bhookh/web/static/app.js`.
- [X] T010 [US4] Update `buildKeyEdgeText` and the receipt table builder in `src/bhookh/web/static/app.js` to use `other_charges_inr`, `other_discount_inr`, `other_discount_label`, `rounding_adjustment_inr`, and `reconciliation_diff_inr` per `contracts/cost-breakdown-reconciliation.md`.

**Checkpoint**: Both CLI and web UI render reconciled itemized math and accurate winner explanations.

---

## Phase 5: Polish & Quality Gates

**Purpose**: Verify zero regressions across tests, linting, formatting, typing, and docstrings.

- [X] T011 Run full quality gates: `uv run pytest && uv run ruff check src tests && uv run ruff format --check src tests && uv run ty check && uv run pydoclint src`.
- [X] T012 Mark all completed tasks `[X]` in `specs/011-reconcile-cost-breakdown/tasks.md` and report completion summary.

---

## Dependencies & Execution Order

- **Phase 1 (T001 → T002 → T003 → T004)** must complete first (blocks Phases 3 and 4).
- **Phase 2 (T005, T006)** can run in parallel with Phase 1 or immediately after.
- **Phase 3 (T007 → T008)** and **Phase 4 (T009 → T010)** can run in parallel after Phase 1.
- **Phase 5 (T011 → T012)** runs after all previous phases complete.
