# Interface Contract: Configuration Module (`bhookh.config`)

**Feature**: `003-simplify-env-settings`
**Date**: 2026-12-18

## Public Module Exports (`bhookh.config`)

- `DEFAULT_MODEL: str = "google_genai:gemini-2.5-flash"`
- `DEFAULT_SWIGGY_MCP_URL: str = "https://mcp.swiggy.com/food"`
- `DEFAULT_ZOMATO_MCP_URL: str = "https://mcp-server.zomato.com/mcp"`
- `DEFAULT_MCP_SCOPES: tuple[str, ...] = ("mcp:tools",)`
- `BhookhSettings(BaseSettings)` — immutable Pydantic settings model
- `get_settings() -> BhookhSettings` — returns a freshly loaded `BhookhSettings()` instance

## Behavioral Contract

1. **Single-Location `.env` Lookup**:
   - `get_settings()` (and `BhookhSettings()`) reads `.env` from the current working directory only.
   - If `.env` does not exist in the current working directory, no error or warning is emitted, and parent directories are NOT searched.
2. **Precedence**:
   - Explicit kwargs / CLI flags > `os.environ` > CWD `.env` > built-in defaults.
3. **Empty Values**:
   - Missing, commented-out, empty (`""`), or whitespace-only (`"   "`) values in `.env` or `os.environ` are treated as unset, so built-in defaults apply.
4. **Extra Variables**:
   - Unrecognized keys in `.env` or `os.environ` are silently ignored.
5. **Secret Safety**:
   - Provider API keys (`google_api_key`, `openai_api_key`, `anthropic_api_key`) are stored as `SecretStr | None` and never appear in plaintext in `repr(settings)` or `str(settings)`.
6. **Model Initialization Contract (`bhookh.agent.nodes.build_default_model`)**:
   - Resolves `chosen = model_name or resolved.model`.
   - Resolves `api_key = resolved.provider_api_key(chosen)`.
   - Calls `init_chat_model(chosen, api_key=api_key)` when `api_key` is non-None, otherwise `init_chat_model(chosen)`.

## CLI Contract (`bhookh.cli.app`)

- No root `@app.callback()` startup loader is required; commands invoke `get_settings()` (directly or through services) which loads environment + CWD `.env` on demand.
- `--model` on `bhookh compare` and `bhookh chat` continues to override both shell `MODEL` and `.env` `MODEL`.
