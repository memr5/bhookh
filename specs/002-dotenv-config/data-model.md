# Data Model: Dotenv Configuration Management

**Feature**: `002-dotenv-config` | **Date**: 2026-12-18

## Entities

### 1. Environment File (`.env`)

Local, untracked key-value configuration file in standard dotenv format, located in the working directory or an ancestor directory (typically the repository root).

| Variable | Type | Required | Default / Fallback | Validation / Normalization Rules |
| :--- | :--- | :--- | :--- | :--- |
| `CONFIG_DIR` | `Path` string | No | `$XDG_CONFIG_HOME/bhookh` or `~/.config/bhookh` | Trimmed; empty/whitespace treated as unset; `~` expanded via `Path.expanduser()` |
| `MODEL` | `str` | No | `google_genai:gemini-2.5-flash` | Trimmed; empty/whitespace falls back to `DEFAULT_MODEL` |
| `SWIGGY_MCP_URL` | `str` (URL) | No | `https://mcp.swiggy.com/food` | Trimmed; empty/whitespace falls back to `DEFAULT_SWIGGY_MCP_URL` |
| `ZOMATO_MCP_URL` | `str` (URL) | No | `https://mcp-server.zomato.com/mcp` | Trimmed; empty/whitespace falls back to `DEFAULT_ZOMATO_MCP_URL` |
| `ZOMATO_REDIRECT_URI` | `str` (URL) | No | `None` (loopback callback) | Trimmed; empty/whitespace resolves to `None` |
| `GOOGLE_API_KEY` | `str` (secret) | Conditional* | *(unset)* | Required when using default Gemini model; never logged or printed; exposed in `os.environ` for provider SDK |
| `XDG_CONFIG_HOME` | `Path` string | No | `~/.config` | Used only when `CONFIG_DIR` is unset; trimmed and `~` expanded |

\* Users switching `MODEL` to another provider may supply that provider's standard API key (e.g., `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) in `.env` and it is similarly loaded into `os.environ` without overriding existing shell values.

### 2. Environment Template (`.env.example`)

Version-controlled reference file at the repository root documenting all 7 variables above with safe defaults or empty placeholders and concise inline comments. Must never contain real secrets or tokens.

### 3. `BhookhSettings` (Runtime Settings)

Existing immutable dataclass (`src/bhookh/config.py`) populated by `get_settings()` after `load_env()` has run:

| Field | Type | Source |
| :--- | :--- | :--- |
| `config_dir` | `Path` | `CONFIG_DIR` → `$XDG_CONFIG_HOME/bhookh` → `~/.config/bhookh` |
| `tokens_path` | `Path` | `config_dir / "tokens.json"` |
| `model` | `str` | CLI `--model` (at command level) → `MODEL` → `DEFAULT_MODEL` |
| `swiggy_mcp_url` | `str` | `SWIGGY_MCP_URL` → `DEFAULT_SWIGGY_MCP_URL` |
| `zomato_mcp_url` | `str` | `ZOMATO_MCP_URL` → `DEFAULT_ZOMATO_MCP_URL` |
| `zomato_redirect_uri` | `str \| None` | `ZOMATO_REDIRECT_URI` → `None` |

## Precedence Resolution Flow

```text
1. Explicit CLI flags (e.g., --model, --redirect-uri)
       ↓ (if omitted)
2. Shell / Process environment variables (already set in os.environ)
       ↓ (if unset)
3. .env file values (loaded with override=False at CLI startup)
       ↓ (if unset, commented out, or empty/whitespace)
4. Built-in defaults (DEFAULT_MODEL, DEFAULT_SWIGGY_MCP_URL, etc.)
```

## Out-of-Scope Internal Constants

These remain module-level constants and are not part of `.env` or `BhookhSettings`:
- `DEFAULT_MCP_SCOPES` (`src/bhookh/config.py`)
- `SWIGGY_LOGOUT_URL` (`src/bhookh/auth/service.py`)
- `CALLBACK_HOST`, `CALLBACK_PATH` (`src/bhookh/auth/callback.py`)
- `_DEFAULT_REDIRECT` / `_DEFAULT_NON_INTERACTIVE_REDIRECT` (`src/bhookh/mcp/client.py`, `src/bhookh/auth/service.py`)
