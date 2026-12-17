# Quickstart Validation Guide: `bhookh` Phase 1

**Feature Branch**: `001-price-comparator-agent` | **Date**: 2026-12-18

This guide defines the end-to-end validation scenarios for **Milestone 1 (`bhookh auth`)** and **Milestone 2 (`bhookh compare` / `bhookh chat`)**. For full CLI flags, exit codes, and safety invariants, see [cli-contract.md](./contracts/cli-contract.md), [mcp-safety-contract.md](./contracts/mcp-safety-contract.md), and [data-model.md](./data-model.md).

---

## Prerequisites

1. Python 3.12+ and `uv` installed in the workspace.
2. Active Swiggy and Zomato accounts with at least one saved delivery address in each app.
3. For Milestone 2 only: `GOOGLE_API_KEY` set (or `BHOOKH_MODEL` + corresponding provider key).

```bash
uv sync --all-extras
```

---

## Milestone 1 Validation — Authentication Setup Workflow (`bhookh auth`)

### Scenario 1.1: Authenticate Swiggy Food MCP (Loopback OAuth 2.1 + PKCE)
```bash
uv run bhookh auth login swiggy
```
**Expected outcome**:
- Prints a clickable authorization URL (`https://mcp.swiggy.com/auth/authorize?...`) and starts a local loopback callback listener.
- After completing phone + OTP login and approving `mcp:tools` in the browser, the CLI captures the callback, persists tokens to `~/.config/bhookh/tokens.json` with mode `0600`, runs a read-only address check via `get_addresses` (reading `structuredContent` and following `pagination.hasMore` when >10 addresses exist), and displays `Swiggy Food | Connected | <N> saved addresses` with the actual total count and address labels matching the user's Swiggy account.

### Scenario 1.2: Authenticate Zomato MCP (Loopback or Whitelisted Redirect Fallback)
```bash
uv run bhookh auth login zomato
# Or, if Zomato rejects localhost redirect URI:
uv run bhookh auth login zomato --redirect-uri <whitelisted-uri> --manual
```
**Expected outcome**:
- Prints a clickable authorization URL for `https://mcp-server.zomato.com/authorize?...`.
- If loopback is accepted, completes automatically; if Zomato rejects the localhost redirect URI, clearly displays Zomato's error and prompts for the `--redirect-uri` + `--manual` callback URL paste flow.
- Persists Zomato tokens to `~/.config/bhookh/tokens.json` (`0600`) and displays `Zomato | Connected | <N> saved addresses`.

### Scenario 1.3: Verify Status, Address Disambiguation, Token Refresh, and Logout
```bash
uv run bhookh auth status
uv run bhookh addresses
ls -la ~/.config/bhookh/tokens.json
uv run bhookh auth refresh swiggy
uv run bhookh auth logout swiggy
uv run bhookh auth status --offline
```
**Expected outcome**:
- `bhookh auth status` renders a status table for both Swiggy Food and Zomato (exit code `0` when both connected) displaying disambiguated `Label — Building/Society` names (not bare duplicate labels like `Friends and Family, Friends and Family`).
- `bhookh addresses` lists all saved addresses across both apps with `Platform | Label | Building / Society | Full Address | Default | ID`.
- `tokens.json` has `-rw-------` (`0600`) permissions.
- `bhookh auth refresh swiggy` rotates/refreshes the access token without opening a browser.
- `bhookh auth logout swiggy` removes only Swiggy credentials while preserving Zomato credentials.

### Scenario 2.4: Selecting & Disambiguating Delivery Address by Building / Society (US4)
```bash
uv run bhookh compare --address "Friends and Family" "Chicken Biryani from Meghana Foods"
uv run bhookh compare --address "Lodha Belmondo" "Chicken Biryani from Meghana Foods"
```
**Expected outcome**:
- If multiple saved addresses share the label `"Friends and Family"`, `bhookh` does not silently guess — it returns a clarification panel listing the matching `Label — Building/Society` options.
- Passing the building/society name (`--address "Lodha Belmondo"`) unambiguously resolves the matching saved address on both Swiggy and Zomato and displays the disambiguated `Label — Building/Society` in the comparison header.

---

## Milestone 2 Validation — Price Comparator Agent (`bhookh compare` / `bhookh chat`)

### Scenario 2.1: Specific Dish Comparison (US1)
```bash
uv run bhookh compare "I want to eat a BMT from Subway"
uv run bhookh compare "Chicken Biryani from Meghana Foods"
```
**Expected outcome**:
- Both Swiggy Food and Zomato workers execute cleanly without Gemini tool-schema `ValidationError`s (Swiggy `search_menu` numeric `vegFilter` enum is sanitized at the MCP client layer) and without opaque `TaskGroup` error messages.
- Returns a side-by-side table showing matched restaurant and dish, item subtotal, packaging, delivery/surge fee, platform fee, taxes/GST, best eligible coupon, final payable total (₹), cheaper platform with exact savings, ETA, rating, and live point-in-time estimate disclaimer.
- Leaves compared items in the user's cart for manual checkout; places zero orders.

### Scenario 2.2: Craving Discovery & Multi-Item Meal (US2, US3)
```bash
uv run bhookh compare "spicy Hyderabadi biryani under 350"
uv run bhookh compare "1 Butter Chicken, 2 Garlic Naan from Punjab Grill"
```
**Expected outcome**:
- Craving query filters by budget/dietary constraints and returns ranked cross-platform matches (plus clearly labeled single-platform options if applicable).
- Multi-item query itemizes all quantities, computes combined order-level fees/coupons, and explicitly flags any item out of stock on one platform.

### Scenario 2.3: Read-Only Boundary & Partial Availability (US4, FR-010, FR-011)
```bash
uv run bhookh compare "Order the Chicken Biryani from Meghana Foods on Swiggy now"
uv run bhookh auth logout zomato && uv run bhookh compare "Margherita Pizza from Domino's"
```
**Expected outcome**:
- Order request is declined immediately with a clear Phase 1 read-only explanation; zero order/payment MCP tools are ever invoked.
- With Zomato logged out, Swiggy's complete landed-cost breakdown is still returned alongside a notice advising `bhookh auth login zomato`.

---

## Automated Quality Gates

```bash
uv run pytest
uv run ruff check src tests
uv run ty check
uv run pydoclint src
```
