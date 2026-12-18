# Data Model: Simplified Environment Settings Loading

**Feature**: `003-simplify-env-settings`
**Date**: 2026-12-18

## Entities

### `BhookhSettings` (Pydantic `BaseSettings`)

Immutable runtime configuration model that loads directly from process environment variables and an optional `.env` file in the current working directory.

**Model Configuration**:
- `env_file = ".env"` (current working directory only; silently ignored if absent)
- `env_file_encoding = "utf-8"`
- `extra = "ignore"` (unrecognized environment/`.env` keys do not fail validation)
- `frozen = True` (immutable after instantiation)

**Fields**:

| Field | Env / `.env` Variable | Type | Default | Validation / Normalization Rules |
| :--- | :--- | :--- | :--- | :--- |
| `config_dir` | `CONFIG_DIR` | `Path` | `$XDG_CONFIG_HOME/bhookh` if `XDG_CONFIG_HOME` is non-empty, else `~/.config/bhookh` | Whitespace-stripped; empty/whitespace treated as unset; tilde (`~`) expanded via `Path.expanduser()` |
| `xdg_config_home` | `XDG_CONFIG_HOME` | `Path \| None` | `None` | Excluded from serialization (`exclude=True`); whitespace-stripped; empty/whitespace treated as unset; tilde (`~`) expanded when used as base for `config_dir` |
| `model` | `MODEL` | `str` | `"google_genai:gemini-2.5-flash"` | Whitespace-stripped; empty/whitespace falls back to `DEFAULT_MODEL` |
| `swiggy_mcp_url` | `SWIGGY_MCP_URL` | `str` | `"https://mcp.swiggy.com/food"` | Whitespace-stripped; empty/whitespace falls back to `DEFAULT_SWIGGY_MCP_URL` |
| `zomato_mcp_url` | `ZOMATO_MCP_URL` | `str` | `"https://mcp-server.zomato.com/mcp"` | Whitespace-stripped; empty/whitespace falls back to `DEFAULT_ZOMATO_MCP_URL` |
| `zomato_redirect_uri` | `ZOMATO_REDIRECT_URI` | `str \| None` | `None` | Whitespace-stripped; empty/whitespace normalized to `None` |
| `google_api_key` | `GOOGLE_API_KEY` | `SecretStr \| None` | `None` | Masked in `repr`/`str`; whitespace-stripped; empty/whitespace normalized to `None` |
| `openai_api_key` | `OPENAI_API_KEY` | `SecretStr \| None` | `None` | Masked in `repr`/`str`; whitespace-stripped; empty/whitespace normalized to `None` |
| `anthropic_api_key` | `ANTHROPIC_API_KEY` | `SecretStr \| None` | `None` | Masked in `repr`/`str`; whitespace-stripped; empty/whitespace normalized to `None` |

**Derived Properties**:

| Property | Type | Derivation |
| :--- | :--- | :--- |
| `tokens_path` | `Path` | `self.config_dir / "tokens.json"` |

**Methods**:

| Method | Signature | Behavior |
| :--- | :--- | :--- |
| `provider_api_key` | `(self, model_name: str \| None = None) -> str \| None` | Resolves the secret API key string for the model's provider prefix (`google_genai:` → `google_api_key`, `openai:` → `openai_api_key`, `anthropic:` → `anthropic_api_key`), using `model_name or self.model`. Returns `None` if unset or provider prefix is unrecognized. |

## Precedence Order

From highest to lowest:
1. Explicit CLI flags (e.g., `--model`) or explicit keyword arguments passed to `BhookhSettings(...)`
2. Process / shell environment variables (`os.environ`)
3. `.env` file in the current working directory (`.env`)
4. Built-in defaults

## Removed Entities / Functions

- `load_env(dotenv_path: Path | None = None) -> Path | None` — removed (replaced by native `BaseSettings` `.env` loading).
- `resolve_config_dir() -> Path` — removed (folded into `BhookhSettings` pre-validation).
- `@app.callback() def _startup()` in `src/bhookh/cli/app.py` — removed (no startup pre-load needed).
