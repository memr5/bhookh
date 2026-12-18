# bhookh

Cross-platform food delivery price comparator CLI for **Swiggy Food** and **Zomato**, built on their official Streamable HTTP MCP servers and a parallel fan-out/fan-in **LangGraph** workflow.

> **Phase 1 Read-Only Safety**: `bhookh` never places orders, initiates payments/UPI, or mutates saved addresses. All order, checkout, payment, and address-mutation MCP tools are deterministically stripped before reaching the LLM. Compared items are left in your Swiggy/Zomato cart so you can complete checkout manually in the app.

## Installation

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --all-extras
```

## Milestone 1: Authenticate Swiggy Food & Zomato (`bhookh auth`)

`bhookh auth` uses OAuth 2.1 + PKCE (`S256`) and RFC 7591 Dynamic Client Registration via the official Python `mcp` SDK. You sign in directly in your browser (phone/email + OTP); `bhookh` never prompts for passwords or OTPs. Tokens are persisted atomically to `~/.config/bhookh/tokens.json` with `0600` permissions.

```bash
# Authenticate both platforms (Swiggy Food first, then Zomato)
uv run bhookh auth login

# Or authenticate one platform at a time
uv run bhookh auth login swiggy
uv run bhookh auth login zomato

# If Zomato rejects localhost callback URIs, use a whitelisted redirect URI + manual paste:
uv run bhookh auth login zomato --redirect-uri <whitelisted-uri> --manual

# Check live connectivity & saved addresses (or --offline / --json)
uv run bhookh auth status
uv run bhookh auth status --offline --json

# Force an OAuth refresh-token exchange without opening a browser
uv run bhookh auth refresh swiggy

# Clear stored credentials for one or both platforms
uv run bhookh auth logout zomato
```

## Milestone 2: Compare Prices (`bhookh compare` & `bhookh chat`)

Configure your LLM provider key (defaults to Google Gemini via `langchain-google-genai`) in a local `.env` file (or export it in your shell):

```bash
cp .env.example .env
# Edit .env and set GOOGLE_API_KEY="your-api-key"
```

### Single-Turn Comparisons

```bash
# Specific dish & restaurant
uv run bhookh compare "Chicken Biryani from Meghana Foods"

# Craving discovery with budget and dietary constraints
uv run bhookh compare "spicy veg Hyderabadi biryani under 350"

# Multi-item meal order
uv run bhookh compare "1 Butter Chicken, 2 Garlic Naan, 1 Gulab Jamun from Punjab Grill"

# Override saved delivery address or emit JSON
uv run bhookh compare --address Work "Burgers from Truffles"
uv run bhookh compare --json "Margherita Pizza from Domino's"
```

### Interactive Multi-Turn Chat REPL

```bash
uv run bhookh chat --address Home
```

Built-in REPL commands:
- `/auth` — Check live Swiggy & Zomato authentication status
- `/address <label>` — Switch active saved delivery address (e.g. `/address Work`)
- `/exit` — Exit the REPL

## Environment Variables (`.env`)

`bhookh` automatically loads a `.env` file from the current working directory (or parent project directory) at startup. Precedence from highest to lowest: **CLI flags → shell environment → `.env` → built-in defaults**. Copy `.env.example` to `.env` to get started (`.env` is gitignored).

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `CONFIG_DIR` | `$XDG_CONFIG_HOME/bhookh` or `~/.config/bhookh` | Directory containing `tokens.json` (`0600`) |
| `MODEL` | `google_genai:gemini-2.5-flash` | LangChain `init_chat_model` identifier |
| `GOOGLE_API_KEY` | *(required for default Gemini model)* | LLM provider API key |
| `XDG_CONFIG_HOME` | `~/.config` | Fallback base directory when `CONFIG_DIR` is unset |
| `SWIGGY_MCP_URL` | `https://mcp.swiggy.com/food` | Override Swiggy Food MCP endpoint |
| `ZOMATO_MCP_URL` | `https://mcp-server.zomato.com/mcp` | Override Zomato MCP endpoint |
| `ZOMATO_REDIRECT_URI` | *(unset; uses loopback by default)* | Optional whitelisted OAuth redirect URI for Zomato |

## Development & Quality Gates

```bash
uv run pytest
uv run ruff check src tests
uv run ty check
uv run pydoclint src
```
