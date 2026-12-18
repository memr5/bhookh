# Quickstart Validation Guide: Cart Links in Final Comparison

**Feature**: `005-comparison-cart-links`
**Date**: 2026-12-19

## Prerequisites

- Python 3.12+ with `uv` installed and project dependencies synced (`uv sync`).
- Reference contracts: [data-model.md](./data-model.md) and [contracts/comparison-output.md](./contracts/comparison-output.md).

## 1. Automated Verification (Offline & Deterministic)

Run the full test suite and static quality gates:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

Expected outcomes:
- Unit tests in `tests/unit/test_comparison_models.py` verify `PlatformQuote.cart_url` validation for valid Swiggy/Zomato web and app deep links, rejection of malformed/untrusted/cross-platform URLs, and automatic clearing when `status != AVAILABLE`.
- Integration tests in `tests/integration/test_comparator_graph.py` verify `cart_url` flows end-to-end through specific-dish, multi-item, craving-discovery, single-platform degradation, and read-only refusal workflows.
- CLI contract tests in `tests/contract/test_compare_cli.py` verify both human-readable Rich output (clickable link + raw URL, partial cart indicator, missing-link guidance, unavailable indicator) and `--json` output (`cart_url` string or `null`).

## 2. Manual CLI Smoke Check (Optional, Live Authenticated Session)

If Swiggy Food and Zomato OAuth sessions are connected (`bhookh auth status`):

1. Run a human-readable comparison:
   ```bash
   uv run bhookh compare "Chicken Biryani from Meghana Foods"
   ```
   Verify:
   - Each restaurant comparison displays a **Cart Links** section below the table.
   - Available platforms with returned links show both a clickable label and the full copyable URL.
   - Any available platform without a direct link displays the manual checkout fallback message.
   - Clicking or copying a link opens the respective app/web cart without placing an order.

2. Run the same query in structured JSON mode:
   ```bash
   uv run bhookh compare "Chicken Biryani from Meghana Foods" --json
   ```
   Verify:
   - `comparisons[0].swiggy.cart_url` and `comparisons[0].zomato.cart_url` are present as validated URL strings or `null`.
