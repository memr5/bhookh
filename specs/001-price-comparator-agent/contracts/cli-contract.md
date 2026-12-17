# CLI Contract: `bhookh`

**Feature Branch**: `001-price-comparator-agent` | **Date**: 2026-12-18

`bhookh` is a Python CLI (`typer` + `rich`) installed via `uv` (`[project.scripts] bhookh = "bhookh.cli.app:app"`). Milestone 1 delivers the `bhookh auth` workflow; Milestone 2 adds `bhookh compare` and `bhookh chat`.

---

## 1. Milestone 1 — Authentication Setup Workflow (`bhookh auth`)

### `bhookh auth login [PLATFORM]`
Interactive OAuth 2.1 + PKCE setup workflow for Swiggy Food and/or Zomato MCP servers.

- **Arguments**:
  - `PLATFORM` (optional): `swiggy` | `zomato` | `all` (default: `all` — runs Swiggy first, then Zomato).
- **Options**:
  - `--no-browser`: Print the clickable authorization URL without auto-launching `webbrowser.open`.
  - `--redirect-uri TEXT`: Override the OAuth callback URI (primarily for Zomato if using a custom whitelisted URI).
  - `--manual`: Skip starting the local loopback HTTP server and prompt the user to paste the final redirect URL after browser sign-in.
  - `--port INTEGER`: Optional fixed local loopback port (default: ephemeral free port on `127.0.0.1`).
  - `--skip-verify`: Store tokens without running the post-login read-only MCP address verification call.
- **UX Flow**:
  1. Loads/initializes `~/.config/bhookh/tokens.json` (`0600`).
  2. Starts the `mcp` SDK `OAuthClientProvider` flow (RFC 8414/9728 discovery → RFC 7591 dynamic client registration → PKCE `S256` authorization URL).
  3. Prints a **clickable terminal link** (Rich OSC-8 hyperlink + raw URL fallback) for the user to complete phone/email + OTP login in their browser. Never prompts for OTPs, passwords, or raw bearer tokens in the CLI.
  4. Captures the authorization code via the local loopback server (`http://127.0.0.1:<port>/callback`). If Zomato rejects the localhost redirect URI during registration/authorization, clearly reports the server's rejection reason and offers the `--redirect-uri` + `--manual` paste-callback flow.
  5. Exchanges code + PKCE verifier for access and refresh tokens and atomically saves them to `~/.config/bhookh/tokens.json` (`0600`).
  6. Unless `--skip-verify` is passed, executes a lightweight read-only MCP call (`get_addresses` / Zomato address list tool) and renders a verification table:
     `Platform | Status | Saved Addresses | Detail`
- **Exit Codes**:
  - `0`: All requested platforms authenticated (and verified).
  - `1`: One or more platforms failed authentication or verification (partial success still saves the succeeded platform's tokens).
  - `2`: Invalid CLI arguments.

### `bhookh auth status`
Checks local token store state and (by default) runs a live read-only MCP health/address check on both platforms.

- **Options**:
  - `--offline`: Inspect local `tokens.json` expiry/presence only without network calls.
  - `--json`: Emit machine-readable JSON array of `PlatformAuthReport`.
- **Output**: Rich status table (`Swiggy Food`, `Zomato`) showing `Connected`, `Expired`, `Not Configured`, `Unreachable`, or `Redirect Rejected`, plus saved address count with disambiguated `Label — Building/Society` names (e.g., `Home — Prestige Shantiniketan`, `Friends and Family — Lodha Belmondo`) and next-step command hint (`bhookh auth login <platform>`). In `--json` mode, each `PlatformAuthReport` includes both `address_labels` (disambiguated display names) and structured `addresses` (`DeliveryLocation` objects with `building_or_society`, `display_name`, `formatted_address`, `address_id`, `is_default`).
- **Exit Codes**:
  - `0`: Both platforms connected (or valid locally in `--offline` mode).
  - `1`: One or both platforms not connected / expired.

### `bhookh auth refresh [PLATFORM]`
Forces an OAuth refresh-token exchange for `swiggy`, `zomato`, or `all` without re-opening a browser.

- **Exit Codes**:
  - `0`: Refresh succeeded and new tokens persisted.
  - `1`: Missing refresh token or refresh rejected (advises running `bhookh auth login <platform>`).

### `bhookh auth logout [PLATFORM]`
Clears stored OAuth tokens and client registration metadata for `swiggy`, `zomato`, or `all` from `~/.config/bhookh/tokens.json` (and invokes Swiggy `/auth/logout` when a token is present).

- **Exit Codes**:
  - `0`: Local credentials cleared.

### `bhookh addresses [PLATFORM]`
Read-only listing of all saved delivery addresses across Swiggy Food and Zomato so users can easily identify building/society names and choose where to order.

- **Arguments**:
  - `PLATFORM` (optional): `swiggy` | `zomato` | `all` (default: `all`).
- **Options**:
  - `--json`: Emit structured JSON mapping platform to `list[DeliveryLocation]` (including `label`, `building_or_society`, `display_name`, `formatted_address`, `address_id`, `is_default`).
- **Output**: Rich table with columns `Platform | Label | Building / Society | Full Address | Default | ID`, plus a tip showing how to pass a building/society name to `bhookh compare --address "<building/society>"` or `/address <building/society>` in `bhookh chat`.
- **Exit Codes**:
  - `0`: At least one requested platform returned addresses (partial availability degrades gracefully with a clear notice for unauthenticated/unreachable platforms).
  - `1`: No requested platform is authenticated or all failed.

---

## 2. Milestone 2 — Price Comparator Commands (`bhookh compare`, `bhookh chat`)

### `bhookh compare QUERY`
Single-turn natural-language food price comparison across Swiggy and Zomato.

- **Arguments**:
  - `QUERY` (required): Natural-language query (e.g., `"Chicken Biryani from Meghana Foods"`, `"spicy biryani under 350"`, `"1 Butter Chicken, 2 Garlic Naan from Punjab Grill"`).
- **Options**:
  - `--address TEXT`: Explicit saved address selector — accepts a label (`"Work"`, `"Home"`), building/society name (`"Prestige Shantiniketan"`, `"Lodha Belmondo"`), street/locality substring, or platform `address_id`. If the selector matches 2+ distinct saved addresses on a platform, `bhookh` asks the user to clarify using the disambiguated `Label — Building/Society` choices rather than silently guessing.
  - `--model TEXT`: Override LLM model string (default from `BHOOKH_MODEL` env var, fallback Google Gemini).
  - `--json`: Emit structured `ComparisonResult` JSON instead of Rich tables.
- **Output**:
  - Resolved delivery address header displaying `Label — Building/Society` (and showing per-platform resolved addresses whenever Swiggy and Zomato resolved to different display names).
  - Side-by-side Rich table per matched restaurant showing: matched item(s) & quantity, variant/portion mismatch flags, item subtotal, packaging fee, delivery/surge fee, platform fee, taxes/GST, applied coupon (code + discount), **Final Payable (₹)**, ETA, rating, and **Cheaper Platform + Savings (₹)**.
  - Partial-availability notice whenever one platform is closed, unserviceable, unauthenticated, or errored.
  - Read-only refusal message if the user asks to place an order (FR-010).
  - Mandatory live point-in-time estimate disclaimer (FR-013).
- **Exit Codes**:
  - `0`: Comparison (or clarification / read-only refusal) returned.
  - `1`: Neither platform authenticated or fatal configuration error (e.g., missing LLM API key).

### `bhookh chat`
Interactive multi-turn CLI REPL for follow-up queries, clarifying ambiguous restaurant/dish matches (FR-012), and switching saved addresses within a session.

- **Options**:
  - `--address TEXT`: Initial saved address label.
  - `--model TEXT`: Override LLM model string.
- **Built-in REPL commands**: `/auth`, `/address` (lists saved addresses with `Label — Building/Society` across connected platforms), `/address <label-or-building>`, `/exit`.

---

## 3. Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `BHOOKH_CONFIG_DIR` | `$XDG_CONFIG_HOME/bhookh` or `~/.config/bhookh` | Directory containing `tokens.json` (`0600`) |
| `BHOOKH_MODEL` | `google_genai:gemini-2.5-flash` | LangChain `init_chat_model` identifier |
| `GOOGLE_API_KEY` | *(required for default Gemini model)* | LLM provider API key |
| `BHOOKH_SWIGGY_MCP_URL` | `https://mcp.swiggy.com/food` | Override Swiggy MCP endpoint (testing/staging) |
| `BHOOKH_ZOMATO_MCP_URL` | `https://mcp-server.zomato.com/mcp` | Override Zomato MCP endpoint (testing/staging) |
| `BHOOKH_ZOMATO_REDIRECT_URI` | *(unset; uses loopback by default)* | Optional whitelisted OAuth callback URI for Zomato |
