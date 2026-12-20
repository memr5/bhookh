# Quickstart Validation Guide: Bhookh Brand Identity & Streamlined Phase 1 UI Redesign

**Branch**: `008-ui-redesign-brand` | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

Use this guide after implementation to verify the redesign end-to-end against every requirement in [spec.md](./spec.md) and [contracts/ui-contracts.md](./contracts/ui-contracts.md).

## 1. Prerequisites

- Python `3.12+` with `uv` installed and project dependencies synced (`uv sync --extra dev`).
- No Node.js toolchain or new third-party Python dependencies are required.

## 2. Automated Quality Gates & Tests

Run the full quality gate suite (must pass with zero failures/warnings):

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

Expected outcomes:
- All existing unit, contract, and integration tests pass untouched (`tests/contract/test_web_api.py` confirms zero backend regressions).
- New UI contract tests in `tests/contract/test_web_ui.py` verify:
  - Phase 1 omits `#welcome-state` and header filter bar (`#chip-veg`, `#chip-budget`, `#chip-fast`, `#budget-panel`).
  - Bowl Smile SVG mark, unified sticky header, sort bar, verdict dock, toast region, live-region announcer, and both dialog shells are present.
  - `app.js` exports `formatINR` and enforces strict official Swiggy/Zomato URL validation with no unsafe `innerHTML` usage.
  - `sw.js` cache name is bumped to `bhookh-shell-v2` and preserves `/api/` network-only routing.
  - `manifest.webmanifest` and regenerated PNG icons (`192×192`, `512×512`, `180×180`) match the Bowl Smile brand palette.

## 3. Live Visual & Interactive Walkthrough

Start the local web server:

```bash
uv run bhookh serve --port 8765
```

Open `http://127.0.0.1:8765/` and verify:

1. **Streamlined Entry & Bowl Smile Brand (US1, US5)**
   - Lands directly on search/results with **no** Welcome hero page and **no** filter chips in the header.
   - Bowl Smile logo (`oo` eyes + terracotta bowl grin + saffron steam curls) appears crisply in the header and browser tab favicon.
   - Check both **Light** (warm cream) and **Dark** (warm obsidian) OS color schemes.
2. **Responsive Layout Matrix (SC-001, SC-006)**
   - Inspect at `320px`, `360px`, `390px`, `412px`, `768px`, and `1440px` widths.
   - Verify zero horizontal page overflow, zero clipped badges/amounts, stacked platform lanes on narrow phones, and equal-height paired lanes with aligned checkout CTAs on desktop.
3. **Order-Independent Live Race (US2)**
   - Submit a comparison query and observe both Swiggy and Zomato lanes enter `checking` immediately after parsing.
   - Confirm elapsed seconds update, slow-wait reassurance appears at `8s` / `22s`, double-submitting the identical query is ignored, and clicking `Cancel` restores the previous view while preserving the typed query.
4. **Comparison Cards, Sorting, Verdict Dock & Share (US1)**
   - Verify winner banner (savings, %, food-equivalent hint, plain-language key-edge text), coupon ticket badge, FSSAI veg circle / non-veg triangle markers, capped item lists with `+N more items`, and hoisted warnings/missing items.
   - Switch between `Biggest savings`, `Lowest total`, and `Fastest ETA` and confirm card order and sticky bottom verdict dock update immediately.
   - Tap `Share` and confirm visible toast feedback above scroll position.
5. **Itemized Receipt Dialog (US3)**
   - Open `Compare full bill` on mobile (`< 640px`, bottom sheet with drag-to-dismiss handle) and desktop (`>= 640px`, centered modal).
   - Confirm every column reconciles exactly to `To pay`, `FREE` delivery badge renders when `0.00`, `—` renders for zero fees, surge/material deltas (`>= ₹10`) are flagged, and closing restores focus and scroll position.
6. **Delivery & Accounts Control Center (US4)**
   - Tap the header address/account pill (or mismatch alert when addresses differ).
   - Verify `Live` vs `Cached` badge, token expiry status, copyable `bhookh auth login` commands with toast appearing *above* the open dialog, saved address selection, `Refresh`, and `Align both` when mismatched.
7. **Accessibility & PWA Update (US5, FR-020, FR-021)**
   - Press `/` or `Cmd+K` / `Ctrl+K` outside inputs to focus search; press `Escape` to close open dialogs; verify focus trap inside dialogs.
   - Toggle `prefers-reduced-motion: reduce` and confirm animations pause.
   - In DevTools → Application → Cache Storage, confirm `bhookh-shell-v2` replaces `bhookh-shell-v1` while `/api/*` requests bypass cache.
