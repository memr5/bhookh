# Contract: CLI & Web PWA UI

**Feature**: `014-address-identity` | **Date**: 2026-12-23

## 1. CLI Contract

### `bhookh addresses [swiggy|zomato|all] [--json]`
- Rich table columns (in order): `Platform`, `Badge`, `Label`, `Building / Society`, `Full Address`, `Default`, `ID`.
- Tip footer references `--swiggy-address <badge>`, `--zomato-address <badge>`, `--address <hint>`, and `/address swiggy <badge>` in `bhookh chat`.
- `--json` emits `{ "<platform>": [ DeliveryLocation, ... ] }` including `badge` and `has_native_id`.

### `bhookh compare <query> [OPTIONS]`
- `--swiggy-address TEXT`: Explicit Swiggy Food saved address selector (`badge` or native `address_id`).
- `--zomato-address TEXT`: Explicit Zomato saved address selector (`badge` or native `address_id`).
- `--address TEXT`: Explicit cross-platform free-text address hint (label, building/society, street substring, badge, or ID).
- `--model TEXT`, `--json`: Unchanged.
- Precedence: `--swiggy-address`/`--zomato-address` > `--address` > in-query hint > platform default.

### `bhookh chat [--address TEXT] [--swiggy-address TEXT] [--zomato-address TEXT] [--model TEXT]`
- Built-in `/address` subcommands:
  - `/address` → prints active per-platform/hint overrides and lists saved addresses table (with `Badge` column).
  - `/address swiggy <badge|id>` → sets Swiggy explicit selector and clears shared hint.
  - `/address zomato <badge|id>` → sets Zomato explicit selector and clears shared hint.
  - `/address clear` → clears Swiggy, Zomato, and shared hint overrides (returns to platform defaults).
  - `/address <hint>` → sets shared free-text hint and clears explicit per-platform selectors.
- Prompt reflects active address state cleanly (e.g., `bhookh[sw:shantiniketan-4k]> `, `bhookh[hint:Work]> `, or `bhookh> `).

### `render_comparison_result` (`src/bhookh/cli/render.py`)
- Always renders both resolved platforms from `result.resolved_addresses` with `display_name` and `badge` (e.g., `Swiggy Food: Friends and Family — Prestige Shantiniketan (shantiniketan-4k) | Zomato: Home — Lodha Belmondo (belmondo-7m)`).
- Renders any `ResolvedAddress.warning` prominently as a yellow warning line/panel.

---

## 2. Web PWA UI Contract (`index.html`, `app.js`, `styles.css`)

### Storage & State
- Storage key: `bhookh.selected_addresses.v2` storing `{ swiggy: string|null, zomato: string|null, hint: string|null }`.
- `runKey` includes query + filters + `JSON.stringify(state.addresses)` so changing either platform's address or hint always triggers a fresh run.

### `#address-sheet`
- Renders two independent radio groups (`role="radiogroup"`) — **Swiggy Food** and **Zomato** — each containing:
  - `"Platform default"` option (`aria-checked="true"` when `state.addresses[platform] === null && !state.addresses.hint`).
  - One card per saved address showing: stable badge pill (`a.badge`), title (`label · building_or_society` or `display_name`), and subtitle (`formatted_address`).
- Active highlight (`is-selected` / `aria-checked="true"`) matched strictly by `a.address_id === state.addresses[platform]` (never by `label` or `display_name`).
- Clicking a saved address card or `"Platform default"` updates state immediately **without closing the sheet**; a **Done** button (plus close `×`, backdrop, and `Esc`) closes the sheet.
- `#custom-address-form` remains below the saved-address groups with helper text mentioning badges (`e.g. shantiniketan-4k, Work, or Prestige Shantiniketan`). Submitting sets `{ swiggy: null, zomato: null, hint: val }` and closes the sheet.
- `#sheet-align-card` ("Align both to X" button) is **removed**.

### Header Pill (`#active-address-label` / `#active-address-sub`)
- Both `null` & no `hint` → `Platform default` / `Address & accounts`.
- `hint` set → `Custom: <hint>` / `Applied to both platforms`.
- One or both explicit IDs set → looked up strictly by `(platform, address_id)` in `state.statusData`, displaying concise per-platform badges (e.g., `Swiggy: shantiniketan-4k · Zomato: Default`), falling back to the raw ID if not yet in cache.

### Results Bar (`#resolved-address-bar`) & Mismatch Banner (`#address-mismatch-banner`)
- `#resolved-address-bar` always renders both platforms present in `result.resolved_addresses` with display name, badge pill, and `(default)` marker when `used_default` is true, plus any `ResolvedAddress.warning` highlighted inline.
- `#address-mismatch-banner` is suppressed when explicit IDs are selected on both platforms; clicking Fix opens `#address-sheet`.

### Interactive Ambiguity Picker (`#clarification-card`)
- When `result.ambiguous_addresses` has entries for Swiggy and/or Zomato, renders per-platform clickable candidate cards (showing badge pill, `display_name`, and `formatted_address`).
- Clicking a candidate sets `state.addresses[platform] = candidate.address_id`, clears `state.addresses.hint = null`, persists to `localStorage`, updates header, and immediately re-runs the comparison query.
