# UI & Client Contracts: Bhookh Brand Identity & Streamlined Phase 1 UI Redesign

**Branch**: `008-ui-redesign-brand` | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

Backend HTTP/SSE contracts defined by feature `007-price-comparison-pwa` (`GET /api/health`, `GET /api/status`, `POST /api/status/refresh`, `POST /api/compare`, and static routes) remain **100% unchanged**. This document defines the public frontend contracts and invariants for `src/bhookh/web/static/`.

## 1. Module Export Contract (`src/bhookh/web/static/app.js`)

- MUST preserve named ES module export:
  ```js
  export function formatINR(raw)
  ```
  - Returns `"—"` for `null`, `undefined`, or non-numeric strings.
  - Normalizes `"-0"`, `"-0.00"` to `"₹0.00"`.
  - Applies Indian grouping (`₹1,23,456.78`).
  - Rounds 3rd+ decimal digits half-up with carry propagation (`"99.995"` → `"₹100.00"`).
  - Never uses floating-point arithmetic.

## 2. DOM & Phase 1 Streamlining Contract (`src/bhookh/web/static/index.html`)

### Removed (MUST NOT be present in Phase 1)
- `#welcome-state` (Welcome / Craving Launchpad hero page)
- `#chip-veg`, `#chip-budget`, `#chip-fast`, `#budget-panel` (header filter bar and filter options)

### Required Structural Elements
- Single unified sticky `<header class="site-header">` containing:
  - `#offline-banner` (integrated inside sticky header flow, `role="status"`, `aria-live="polite"`)
  - Bowl Smile inline SVG brand mark + wordmark
  - `#address-trigger` (`aria-haspopup="dialog"`, `aria-controls="address-sheet"`) showing active address label and live/cached platform status dots
  - `#search-form` with `#query-input` (`type="search"`), `#query-clear` button, and `#search-submit` (`Compare`) button
- `#zero-auth-notice` (calm two-step onboarding card when `any_connected === false`, with copyable `bhookh auth login swiggy` / `zomato` commands and direct `Check status` button)
- `#recent-section` (recent searches chips when stored in `localStorage`)
- `#address-mismatch-banner` (clickable warning when Swiggy and Zomato resolved different addresses; opens `#address-sheet`)
- `#sort-bar` (`Biggest savings`, `Lowest total`, `Fastest ETA` buttons shown when `comparisons.length > 1`)
- `#progress-section` (order-independent dual-lane Live Race card with Swiggy & Zomato lanes, elapsed timer, slow-wait reassurance slot, rotating cue, and `#cancel-compare` button)
- `#skeleton-section` (layout-matched loading placeholders)
- `#results-section` (comparison cards)
- `#verdict-dock` (sticky bottom quick-action winner bar; hidden when top card is visible, any dialog is open, or an input is focused)
- `#toast-region` (`aria-live="polite"`, `z-index` strictly above dialogs/sheets)
- `#sr-announcer` (`class="sr-only"`, `aria-live="polite"` for concise comparison winner summary)
- `#bill-sheet` (`role="dialog"`, `aria-modal="true"`) — Itemized Receipt
- `#address-sheet` (`role="dialog"`, `aria-modal="true"`) — Delivery & Accounts

## 3. Outbound Request Contract (`POST /api/compare`)

Because Phase 1 removes the header filter bar, outbound requests always send neutral filters:

```json
{
  "query": "<trimmed user input>",
  "address": "<selected address label/id or null>",
  "prior_context": "<prior query when answering clarification or null>",
  "filters": {
    "dietary": "any",
    "max_budget_inr": null,
    "fast_delivery": false
  }
}
```

## 4. Cart URL Security Contract

`safeCartUrl(platform, raw)` MUST mirror `src/bhookh/models/comparison.py:validate_platform_cart_url`:

| Platform | Allowed HTTPS Hosts (exact or subdomain) | Allowed App Scheme |
|----------|------------------------------------------|--------------------|
| `swiggy` | `swiggy.com`, `swiggy.onelink.me` | `swiggy:` (non-empty host or path) |
| `zomato` | `zomato.com`, `zoma.to`, `zomato.onelink.me` | `zomato:` (non-empty host or path) |

- All `http:`, `javascript:`, `data:`, whitespace-containing, malformed, or foreign-host URLs MUST return `null`.
- Unvalidated URLs MUST NOT be rendered as `<a href>` or included in `Share` output.

## 5. Share Summary Contract

Clicking `Share` on a comparison card generates plain text containing only verified data:
- **Clean winner**: restaurant name, winning platform, final total, rival total, exact savings (and validated winner checkout link if present).
- **Exact tie**: restaurant name, tied total, faster ETA if known.
- **Incomplete cart**: restaurant name, partial-comparison note, per-platform available totals (never claiming a winner).
- **Single-platform**: restaurant name, available platform total, rival status label (never fabricating rival price).

Uses `navigator.share()` when available, falling back to `navigator.clipboard.writeText()` (or legacy hidden textarea copy fallback) with a visible confirmation toast.

## 6. PWA & Caching Contract (`sw.js`, `manifest.webmanifest`, `icons/`)

- `sw.js`:
  - `CACHE_NAME` bumped to `"bhookh-shell-v2"` (superseding `"bhookh-shell-v1"`).
  - Activate handler deletes all older cache keys.
  - `/api/*` and cross-origin requests remain strictly network-only.
- `manifest.webmanifest`:
  - `name` / `short_name`: `"Bhookh"` / `"Bhookh"`
  - `display`: `"standalone"`, `start_url`: `"/"`
  - `theme_color`: `"#FAF6F0"`, `background_color`: `"#FAF6F0"`
  - Icons: `/icons/icon-192.png` (`192×192`), `/icons/icon-512.png` (`512×512`)
- `icons/`:
  - `icon-192.png` (valid `192×192` PNG depicting Bowl Smile)
  - `icon-512.png` (valid `512×512` PNG depicting Bowl Smile)
  - `apple-touch-icon.png` (valid `180×180` PNG depicting Bowl Smile)
- `index.html`:
  - Inline `data:image/svg+xml` Bowl Smile `<link rel="icon">`
  - Dual `<meta name="theme-color">` media queries (`prefers-color-scheme: light` → `#FAF6F0`, `dark` → `#12100E`).

## 7. Keyboard, Dialog & Accessibility Contract

- Search focus shortcut: `/` or `Cmd+K` / `Ctrl+K` focuses `#query-input` when focus is not inside an `INPUT`, `TEXTAREA`, or `contentEditable`.
- Dialogs (`#bill-sheet`, `#address-sheet`):
  - Bottom sheet with drag-to-dismiss handle below `640px`; centered modal dialog at `640px` and wider.
  - Trap `Tab` / `Shift+Tab` inside the open dialog.
  - `Escape` or backdrop click closes the dialog.
  - Restore focus to the opening trigger and preserve exact `window.scrollY`.
- Reduced motion (`prefers-reduced-motion: reduce`): pause blinking eyes, steam curls, shimmer skeletons, and transition animations.
- Reduced transparency (`prefers-reduced-transparency: reduce`): solid opaque surfaces for header, dock, and backdrop overlays.
- High contrast / forced colors (`forced-colors: active` / `prefers-contrast: more`): explicit visible borders on active/selected/winner states.
