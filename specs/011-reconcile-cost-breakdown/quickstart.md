# Quickstart Validation: Reconcile Cost Breakdown Math

**Feature**: `011-reconcile-cost-breakdown` | **Date**: 2026-12-22

## Prerequisites

- Python 3.12+ with `uv` dependencies installed (`uv sync`).

## Automated Verification Scenarios

1. **Domain Model & Math Reconciliation**:
   - Run `uv run pytest tests/unit/test_comparison_models.py`.
   - Confirm:
     - New optional fields default to `0.00` / `None` for backward compatibility.
     - `rounding_adjustment_inr` accepts negative, zero, and positive `Decimal` values quantized to 2 places.
     - `other_charges_inr` and `other_discount_inr` reject negative values.
     - `reconciliation_diff_inr` equals `0.00` for the Burger King Zomato waiver scenario (`75 + 66 + 14.99 + 5.26 - 63.74 = 97.51`) and Swiggy bundled-charges + rounding scenario (`75 + 26.98 + 0.02 = 102.00`).
     - `reconciliation_diff_inr` surfaces exact residual difference when a quote omits a line item.

2. **CLI Table & JSON Output**:
   - Run `uv run pytest tests/contract/test_compare_cli.py`.
   - Confirm:
     - Non-zero `Other Charges`, `Discount / Waiver`, `Rounding`, and `Unexplained Adj.` rows appear when applicable.
     - Clean quotes without adjustments omit spurious zero-value rows.
     - `--json` output includes `other_charges_inr`, `other_discount_inr`, `other_discount_label`, `rounding_adjustment_inr`, `reconciliation_diff_inr`, and `is_reconciled`.

3. **Web UI Contract & Receipt Reconciliation**:
   - Run `uv run pytest tests/contract/test_web_ui.py tests/contract/test_web_api.py`.
   - Confirm existing receipt labels remain intact and new adjustment/waiver/other-charges fields flow cleanly with no `innerHTML` regressions.

4. **Full Quality Gate Suite**:
   - `uv run pytest`
   - `uv run ruff check src tests`
   - `uv run ruff format --check src tests`
   - `uv run ty check`
   - `uv run pydoclint src`
