<div align="center">

<img src="docs/assets/banner.svg" alt="Bhookh — Live landed-price food delivery comparator for Swiggy Food and Zomato" width="100%">

<br/>

<p>
  <strong>Compare the real, checkout-ready price of your food order across Swiggy Food &amp; Zomato — in parallel, from your terminal or mobile PWA.</strong>
</p>

<p>
  <a href="https://github.com/memr5/bhookh/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/memr5/bhookh/ci.yml?branch=main&style=flat-square&label=CI" alt="CI Status"></a>
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/Orchestration-LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white" alt="LangGraph">
  <img src="https://img.shields.io/badge/Protocol-MCP_Streamable_HTTP-E85D2A?style=flat-square" alt="MCP Streamable HTTP">
  <img src="https://img.shields.io/badge/Safety-Read--Only_Enforced-158057?style=flat-square" alt="Read-Only Safe">
  <img src="https://img.shields.io/badge/Package_Manager-uv-DE5FE9?style=flat-square&logo=uv&logoColor=white" alt="uv">
  <img src="https://img.shields.io/badge/Code_Style-Ruff-D7FF64?style=flat-square&logo=ruff&logoColor=black" alt="Ruff">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-blue?style=flat-square" alt="Apache 2.0 License"></a>
</p>

<p>
  <a href="#why-bhookh">Why bhookh?</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#usage">CLI &amp; Web PWA</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#safety--privacy">Safety &amp; Privacy</a> •
  <a href="#configuration">Configuration</a> •
  <a href="#development">Development</a>
</p>

</div>

---

## Why bhookh?

Menu prices on food delivery apps rarely tell the truth. By the time packaging charges, delivery fees, surge/rain fees, GST, platform fees, and coupon eligibility kick in, the cheaper menu often becomes the more expensive checkout.

**`bhookh`** connects directly to the official **Swiggy Food** and **Zomato** Streamable HTTP MCP servers using your own OAuth 2.1 sessions, fans out both lookups in parallel via **LangGraph**, builds live carts with best-effort coupons, reconciles every rupee with exact `Decimal` arithmetic, and hands you direct checkout links — **without ever placing an order or initiating a payment**.

---

## Key Features

- **True Landed-Cost Breakdown** — Compares item subtotals, packaging, delivery, surge/rain fees, GST, platform fees, and applied coupon discounts, reconciled to the paisa (`Decimal`, never `float`).
- **Parallel Fan-Out / Fan-In Agent** — Queries Swiggy Food and Zomato concurrently with per-platform fault isolation (if one platform is closed, rate-limited, or unauthenticated, the other still returns a full quote).
- **Three Interfaces, One Core** — Use the single-shot CLI (`bhookh compare`, Rich tables or `--json`), an interactive multi-turn REPL (`bhookh chat`), or the mobile-first **Bowl Smile** Progressive Web App (`bhookh serve`) with live SSE progress lanes and an itemized receipt drawer.
- **Deterministic Read-Only Safety** — A deny-first MCP tool filter strips order placement, checkout submission, payment/UPI, and address-mutation tools *before* they ever reach the LLM.
- **OAuth 2.1 + PKCE (`S256`)** — Browser sign-in via RFC 7591 Dynamic Client Registration. Never asks for passwords or OTPs; tokens are stored atomically at `0600`.
- **Privacy-First Observability** — Opt-in LangSmith tracing (`LANGSMITH_TRACING=false` by default) with automatic redaction of API keys, OAuth tokens, Indian phone numbers, emails, street addresses, PIN codes, and GPS coordinates.

---

## Quick Start

### Prerequisites

- **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/)
- An LLM provider API key (defaults to Google Gemini via `GOOGLE_API_KEY`; any LangChain `init_chat_model` provider is supported via `MODEL`)
- Active Swiggy Food and/or Zomato accounts

### 1. Install

```bash
git clone https://github.com/memr5/bhookh.git
cd bhookh
uv sync --all-extras
```

### 2. Configure your LLM key

```bash
cp .env.example .env
# Edit .env and set GOOGLE_API_KEY="your-api-key"
```

### 3. Authenticate Swiggy Food & Zomato

Sign in directly in your browser (phone/email + OTP). Credentials are stored locally at `~/.config/bhookh/tokens.json` with `0600` permissions.

```bash
# Authenticate both platforms (Swiggy Food first, then Zomato)
uv run bhookh auth login

# Or authenticate one platform at a time
uv run bhookh auth login swiggy
uv run bhookh auth login zomato
```

> [!TIP]
> If Zomato rejects localhost callback URIs in your environment, pass a whitelisted redirect URI with manual paste:
> ```bash
> uv run bhookh auth login zomato --redirect-uri <whitelisted-uri> --manual
> ```

### 4. Compare Prices

```bash
# Single-shot CLI comparison
uv run bhookh compare "Chicken Biryani from Meghana Foods"

# Or launch the mobile-first Web PWA (http://127.0.0.1:8000)
uv run bhookh serve
```

---

## Usage

### Mobile-First Web PWA (`bhookh serve`)

Launch the local Starlette ASGI server with real-time SSE progress lanes, side-by-side platform cards, an itemized receipt drawer, address alignment controls, and automatic light/dark theming:

```bash
uv run bhookh serve
# Custom host, port, or model
uv run bhookh serve --host 127.0.0.1 --port 8001 --model google_genai:gemini-2.5-flash
```

### Single-Shot CLI (`bhookh compare`)

```bash
# Specific dish & restaurant
uv run bhookh compare "Chicken Biryani from Meghana Foods"

# Craving discovery with budget & dietary constraints
uv run bhookh compare "spicy veg Hyderabadi biryani under 350"

# Multi-item meal order
uv run bhookh compare "1 Butter Chicken, 2 Garlic Naan, 1 Gulab Jamun from Punjab Grill"

# Target a saved delivery address (shared hint or per-platform selector)
uv run bhookh compare --address Work "Burgers from Truffles"
uv run bhookh compare --swiggy-address <badge-or-id> --zomato-address <badge-or-id> "Masala Dosa"

# Machine-readable JSON output for scripts & pipelines
uv run bhookh compare --json "Margherita Pizza from Domino's"
```

### Interactive Multi-Turn REPL (`bhookh chat`)

```bash
uv run bhookh chat --address Home
```

Built-in REPL commands:
- `/auth` — Check live Swiggy & Zomato session status
- `/address` — List saved addresses across connected platforms
- `/address <hint>` — Set a shared free-text address hint (e.g. `/address Work`)
- `/address swiggy <badge|id>` / `/address zomato <badge|id>` — Pin per-platform address selectors
- `/address clear` — Reset active address selectors
- `/exit` — Exit the REPL

### Auth & Saved Address Commands

```bash
# Inspect live connectivity & saved addresses (or --offline / --json)
uv run bhookh auth status
uv run bhookh auth status --offline --json

# List saved addresses with deterministic per-platform badges
uv run bhookh addresses

# Force an OAuth refresh-token exchange without opening a browser
uv run bhookh auth refresh swiggy

# Clear stored credentials for one or both platforms
uv run bhookh auth logout zomato
```

---

## Architecture

`bhookh` follows strict layered separation: core packages (`models`, `config`, `auth`, `mcp`, `agent`, `observability`) are completely UI-agnostic and shared across the CLI, REPL, and Starlette PWA.

```mermaid
flowchart LR
    UI["CLI / Chat REPL / Web PWA (SSE)"] --> Parse["parse_query"]
    subgraph Workflow["LangGraph Fan-Out / Fan-In"]
        direction TB
        Parse
        Swiggy["swiggy_node"]
        Zomato["zomato_node"]
        Synth["synthesize (Decimal math)"]
        Parse -->|"ORDER_ATTEMPT"| Synth
        Parse --> Swiggy
        Parse --> Zomato
        Swiggy --> Synth
        Zomato --> Synth
    end
    Swiggy --> Policy["Deny-First MCP Policy + OAuth 2.1 PKCE"]
    Zomato --> Policy
    Policy --> SwiggyMCP["Swiggy Food MCP (mcp.swiggy.com/food)"]
    Policy --> ZomatoMCP["Zomato MCP (mcp-server.zomato.com/mcp)"]
```

### Repository Map

```text
src/bhookh/
├── agent/          # LangGraph workflow, parallel platform nodes, compaction middleware
├── auth/           # OAuth 2.1 + PKCE (S256), RFC 7591 DCR, loopback callback, 0600 token store
├── cli/            # Thin Typer + Rich shell (auth, addresses, compare, chat, serve)
├── mcp/            # Streamable HTTP MCP client, deny-first safety policy, schema sanitizer & overrides
├── models/         # Strict Pydantic v2 comparison & reconciled Decimal cost models
├── observability/  # Opt-in LangSmith tracing, session threads, and Indian PII/secret anonymizer
├── web/            # Starlette ASGI server, SSE streaming, and Bowl Smile mobile-first PWA
└── config.py       # Single-source-of-truth pydantic-settings configuration
```

---

## Safety & Privacy

> [!IMPORTANT]
> **Phase 1 Read-Only Guarantee**: `bhookh` never places orders, initiates payments/UPI, or mutates saved addresses. Compared items remain in your Swiggy/Zomato cart so you can verify and complete checkout manually in the official app.

| Control | Implementation |
| :--- | :--- |
| **Tool Filtering** | Deny-first glob policy (`src/bhookh/mcp/policy.py`) deterministically strips `*place_order*`, `*create_order*`, `*cancel_order*`, `*checkout*`, `*pay*`, `*upi*`, and address/account mutation tools before LLM binding. |
| **Order-Attempt Guard** | `parse_query` short-circuits explicit order-placement requests straight to synthesis without invoking platform tools. |
| **Credential Storage** | OAuth tokens are written atomically to `~/.config/bhookh/tokens.json` (`0600` file / `0700` dir) and never logged or printed. |
| **Monetary Precision** | All prices, fees, discounts, and savings use exact `Decimal` arithmetic (`src/bhookh/models/comparison.py`). |
| **Telemetry Default** | Zero telemetry by default (`LANGSMITH_TRACING=false`). When enabled, regex PII & secret redaction runs locally before data leaves your machine. |

---

## Configuration

`bhookh` loads `.env` from the current working directory. Precedence (highest to lowest): **CLI flags → shell environment → `.env` → built-in defaults**. See [`.env.example`](.env.example) for a complete template.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `GOOGLE_API_KEY` | *(required for default Gemini)* | LLM provider API key (or set your provider's key when overriding `MODEL`) |
| `MODEL` | `google_genai:gemini-2.5-flash` | LangChain `init_chat_model` identifier |
| `CONFIG_DIR` | `$XDG_CONFIG_HOME/bhookh` or `~/.config/bhookh` | Directory containing `tokens.json` (`0600`) |
| `XDG_CONFIG_HOME` | `~/.config` | Fallback config root when `CONFIG_DIR` is unset |
| `SWIGGY_MCP_URL` | `https://mcp.swiggy.com/food` | Swiggy Food Streamable HTTP MCP endpoint |
| `ZOMATO_MCP_URL` | `https://mcp-server.zomato.com/mcp` | Zomato Streamable HTTP MCP endpoint |
| `ZOMATO_REDIRECT_URI` | *(unset; loopback callback)* | Optional whitelisted OAuth redirect URI for Zomato |

<details>
<summary><strong>Optional: LangSmith Observability &amp; PWA Feedback Setup</strong></summary>

`bhookh` supports opt-in, end-to-end tracing and Web PWA thumbs up/down feedback via **LangSmith** across `bhookh compare`, `bhookh chat`, and `bhookh serve`.

- **Disabled by default (`LANGSMITH_TRACING=false`)**: Zero telemetry is sent and no LangSmith client is created.
- **Fail-fast when enabled (`LANGSMITH_TRACING=true`)**: Startup validation checks `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT`, `LANGSMITH_AGENT_ID`, `LANGSMITH_AGENT_ENVIRONMENT`, and legacy project-variable conflicts (`LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, `LANGCHAIN_SESSION` are rejected because `bhookh` routes exclusively via Agent Addressing). Runtime outages are fault-isolated and never fail a comparison.

```dotenv
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=<your-langsmith-api-key>
LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com   # US: api.smith.langchain.com | EU: eu.api.smith.langchain.com
LANGSMITH_AGENT_ID=bhookh
LANGSMITH_AGENT_ENVIRONMENT=local                         # local | production | development | staging
# LANGSMITH_WORKSPACE_ID=                                 # Optional; for org-scoped multi-workspace keys
# LANGSMITH_HIDE_INPUTS=false                             # Escape hatch: replace inputs with {}
# LANGSMITH_HIDE_OUTPUTS=false                            # Escape hatch: replace outputs with {} (suppresses token/cost attribution)
```

**Automatic Local Redaction**: Before any trace or PWA feedback leaves your machine, `bhookh` redacts API keys (`AIza*`, `lsv2_*`, `sk-*`), OAuth/refresh tokens, `Bearer` headers, JWTs, OAuth `?code=` params, Indian phone numbers, emails, street/flat/building details, 6-digit PIN codes, and GPS coordinates — while preserving address labels (`Home`, `Work`), restaurant/dish names, coupon codes, and itemized INR prices.

</details>

---

## Development

This repository follows a spec-driven development workflow governed by [`.specify/memory/constitution.md`](.specify/memory/constitution.md) (Simplicity First, Explicit Over Implicit, Strict Read-Only Safety, Clean Layering, TDD, and Static Quality).

Run all five automated quality gates locally:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

---

## License

Copyright 2026 Meet Ranoliya. Licensed under the [Apache License, Version 2.0](LICENSE).

---

## Project Note & Disclaimer

`bhookh` is an independent open-source personal utility and reference implementation for multi-MCP LangGraph agent engineering. It is **not affiliated with, endorsed by, or sponsored by Swiggy or Zomato**. All platform names, logos, and trademarks belong to their respective owners.
