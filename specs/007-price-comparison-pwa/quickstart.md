# Quickstart & Validation Guide: Mobile-First Price Comparison Web App

**Feature**: `007-price-comparison-pwa`
**Date**: 2026-12-20

## Prerequisites

- Python 3.12+ with `uv` installed
- Dependencies synced: `uv sync --extra dev`
- For live comparisons (optional for automated tests):
  - At least one platform authenticated via `uv run bhookh auth login`
  - LLM API key configured in `.env` (e.g., `GOOGLE_API_KEY`)

## 1. Automated Verification (Offline & Deterministic)

Run the full quality gate suite before shipping:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

Expected outcome: All tests pass offline without touching `.env` or `~/.config/bhookh/tokens.json`, and all lint/type/docstring checks report zero errors.

## 2. Desktop Browser Launch (Default Local-Only Mode)

```bash
uv run bhookh serve
```

Open `http://127.0.0.1:8000` in your desktop browser.

Expected outcome:
- Centered phone-width layout (up to 430px wide) on a warm light backdrop.
- Top bar displays active delivery address and Swiggy Food / Zomato connection status badges loaded once from `GET /api/status`.
- Submitting `"Chicken Biryani from Meghana Foods"` immediately displays skeleton cards and streams live progress updates (`parsing` → parallel platform checks → `synthesizing` → `result`).
- Side-by-side comparison cards render exact INR (`₹`) totals, winner badge, savings amount, expandable bottom-sheet bill breakdown drawer, disclaimer, and cart action buttons.
- Running 5 consecutive searches without tapping Refresh makes **zero** additional `GET /api/status` or `POST /api/status/refresh` platform calls.

## 3. iPhone Testing on Local / Private Network

Bind explicitly to your network interface or private network IP (e.g., LAN or Tailscale):

```bash
uv run bhookh serve --host 0.0.0.0 --port 8000
```

Open `http://<your-machine-ip>:8000` in Safari on your iPhone.

Expected outcome:
- Edge-to-edge mobile layout with zero horizontal overflow (375px–430px viewports) and safe-area padding for notch/home indicator.

## 4. iPhone Home Screen Installation (PWA)

Full Safari Home Screen standalone + offline shell caching requires HTTPS:

1. Expose the local server over HTTPS using a private-network TLS proxy (for example, `tailscale serve https / http://127.0.0.1:8000`).
2. Open the HTTPS URL in iPhone Safari.
3. Tap **Share → Add to Home Screen**.
4. Launch **bhookh** from the Home Screen.

Expected outcome:
- Opens in standalone app chrome with the `bhookh` name, icon, and warm orange theme color.
- Turning on Airplane Mode and reopening shows the cached app shell with an explicit `"You are offline — live prices require an internet connection"` banner and **no** stale live prices.

## 5. Edge-Case Smoke Checks

Verify via `POST /api/compare` (see [contracts/http-api.md](./contracts/http-api.md)) or interactively in the browser:

- **Empty query**: Inline prompt prevents submission.
- **Order attempt** (e.g. `"Place order for Masala Dosa now"`): Read-only refusal banner displayed; no platform search executed.
- **Ambiguous query**: Inline follow-up card retains prior query context when answered.
- **Partial availability / expired auth**: Healthy platform quote and cart link stay visible; unavailable platform shows its status reason and `bhookh auth login <platform>` hint.
- **Missing cart link**: Shows manual-open guidance instead of a broken link.
- **Recent searches**: Submitting a query saves it locally, tapping re-runs it immediately, and clearing removes it permanently across reloads.
