# Quickstart Validation Guide: Fix Non-Clickable Swiggy Cart Link in Web App

**Feature**: `012-fix-swiggy-cart-link` | **Date**: 2026-12-23

## Prerequisites

- Repo environment installed via `uv` (`Python 3.12+`).
- Authenticated Swiggy Food & Zomato sessions for live end-to-end verification (`bhookh auth login swiggy` / `zomato`).

## 1. Automated Verification

Run the targeted suites:

```bash
uv run pytest tests/unit/test_mcp_client.py tests/integration/test_comparator_graph.py
```

Run full project quality gates:

```bash
uv run pytest && uv run ruff check src tests && uv run ruff format --check src tests && uv run ty check && uv run pydoclint src
```

Confirm no forbidden DOM sinks remain in `app.js`:

```bash
grep -nE 'innerHTML|outerHTML|document\.write' src/bhookh/web/static/app.js || echo "NONE FOUND"
```

## 2. Live End-to-End Verification (CLI & Web SSE)

1. Run live CLI comparison and verify `comparisons[0].swiggy.cart_url == "https://www.swiggy.com/checkout"` (while Zomato remains unchanged):
   ```bash
   uv run bhookh compare "Margarita pizza from Grove Pizza" --json
   ```
2. Start a temporary web server (`uv run bhookh serve`), issue a `POST /api/compare` request with `{"query": "Margarita pizza from Grove Pizza"}`, and verify the SSE `event: result` frame emits `result.comparisons[0].swiggy.cart_url == "https://www.swiggy.com/checkout"` (and matching Zomato URL).
3. **Stop the temporary `bhookh serve` process cleanly** once verified.

## 3. Manual Browser Check

1. Hard-reload or reopen `http://127.0.0.1:8000` and verify Service Worker cache `bhookh-shell-v4` is active.
2. Confirm `"Open Swiggy cart"` is clickable on the comparison card (single button, no copy control/raw URL text), itemized bill drawer, sticky verdict dock (when Swiggy wins), and share summary.
