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

`bhookh` automatically loads a `.env` file from the current working directory. Precedence from highest to lowest: **CLI flags → shell environment → `.env` → built-in defaults**. Copy `.env.example` to `.env` to get started (`.env` is gitignored).

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `CONFIG_DIR` | `$XDG_CONFIG_HOME/bhookh` or `~/.config/bhookh` | Directory containing `tokens.json` (`0600`) |
| `MODEL` | `google_genai:gemini-2.5-flash` | LangChain `init_chat_model` identifier |
| `GOOGLE_API_KEY` | *(required for default Gemini model)* | LLM provider API key |
| `XDG_CONFIG_HOME` | `~/.config` | Fallback base directory when `CONFIG_DIR` is unset |
| `SWIGGY_MCP_URL` | `https://mcp.swiggy.com/food` | Override Swiggy Food MCP endpoint |
| `ZOMATO_MCP_URL` | `https://mcp-server.zomato.com/mcp` | Override Zomato MCP endpoint |
| `ZOMATO_REDIRECT_URI` | *(unset; uses loopback by default)* | Optional whitelisted OAuth redirect URI for Zomato |

For optional LangSmith tracing variables (`LANGSMITH_*`), see [Observability (LangSmith)](#observability-langsmith) and `.env.example`.

## Observability (LangSmith)

`bhookh` supports opt-in, end-to-end tracing and Web PWA result feedback via **LangSmith** across `bhookh compare`, `bhookh chat`, and `bhookh serve`.

### Opt-In & Fail-Fast Behavior

- **Disabled by default (`LANGSMITH_TRACING=false`)**: Zero telemetry is sent, no LangSmith client is created, and any leftover/incomplete `LANGSMITH_*` variables are ignored.
- **Fail-fast when enabled (`LANGSMITH_TRACING=true`)**: Startup validation checks `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT`, `LANGSMITH_AGENT_ID`, `LANGSMITH_AGENT_ENVIRONMENT`, and legacy project-variable conflicts before running a comparison or starting the server. Runtime LangSmith outages are fault-isolated and never fail a comparison or corrupt `--json` output.

### One-Time LangSmith UI Setup

1. Sign in to LangSmith (APAC UI: `https://apac.smith.langchain.com`) and generate an API key.
2. Create an agent named **`bhookh`** with environments **`local`** and **`production`** (`development` and `staging` are also supported).
3. Add the following to your gitignored `.env` file:

```dotenv
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=<your-langsmith-api-key>
LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com
LANGSMITH_AGENT_ID=bhookh
LANGSMITH_AGENT_ENVIRONMENT=local
# LANGSMITH_WORKSPACE_ID=   # Optional; only needed for org-scoped multi-workspace keys
```

### Region Endpoints & Legacy Project-Variable Rule

- **Regions**: Defaults to **APAC** (`https://apac.api.smith.langchain.com`). Override `LANGSMITH_ENDPOINT` for **US** (`https://api.smith.langchain.com`) or **EU** (`https://eu.api.smith.langchain.com`).
- **No legacy project variables**: `bhookh` routes traces exclusively via LangSmith Agent Addressing (`LANGSMITH_AGENT_ID` + `LANGSMITH_AGENT_ENVIRONMENT`). Do **not** set `LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT`, or `LANGCHAIN_SESSION` while `LANGSMITH_TRACING=true`—startup validation will fail fast if any of them are present.

### Privacy-By-Default Redaction & Hide Flags

- **Automatic regex redaction** runs before data leaves your machine across trace inputs, outputs, errors, metadata, and Web PWA feedback comments:
  - **Redacted**: API keys (`GOOGLE_API_KEY`, `LANGSMITH_API_KEY`, `AIza*`, `lsv2_*`, `sk-*`), OAuth/refresh tokens, `Bearer`/`Authorization` headers, JWTs, OAuth URL `?code=...` params, Indian phone numbers, emails, street/flat/house/building address details, 6-digit Indian PIN codes, and high-precision GPS coordinates.
  - **Preserved**: Delivery address labels (`Home`, `Work`), restaurant & dish names, coupon codes (e.g. `FLAT150`), numeric menu/restaurant IDs, itemized INR prices, and non-PII outcome metadata.
- **Full-hide escape hatch**: Set `LANGSMITH_HIDE_INPUTS=true` and/or `LANGSMITH_HIDE_OUTPUTS=true` to replace trace inputs/outputs with `{}` while retaining trace structure, timings, tags, non-PII metadata, and error/metadata redaction.
  - *Tradeoff*: Setting `LANGSMITH_HIDE_OUTPUTS=true` strips provider `usage_metadata` from LLM outputs, which suppresses automatic LLM token and cost attribution in LangSmith while enabled.

### Session Threads & Web PWA Feedback

- **Multi-turn & per-tab threads**: `bhookh chat` groups all turns in a REPL session under one shared LangSmith `thread_id`; `bhookh serve` persists a per-tab `session_id` in browser `sessionStorage` so comparisons in the same tab share a thread while separate tabs stay isolated.
- **Web PWA thumbs up/down feedback**: When tracing is enabled, completed comparisons show a compact feedback bar (thumbs up/down + optional 500-character redacted comment) linked directly to that comparison's LangSmith trace via `POST /api/feedback`. When tracing is disabled, the feedback bar stays hidden and `POST /api/feedback` returns `503`.

## Development & Quality Gates

```bash
uv run pytest
uv run ruff check src tests
uv run ty check
uv run pydoclint src
```
