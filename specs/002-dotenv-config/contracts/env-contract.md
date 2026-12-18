# Contract: Environment & `.env` Configuration Interface

**Feature**: `002-dotenv-config` | **Date**: 2026-12-18

## Public Configuration API (`bhookh.config`)

### `load_env(dotenv_path: Path | None = None) -> Path | None`

Loads environment variables from a `.env` file into `os.environ` without overriding already-set process environment variables.

- **Inputs**:
  - `dotenv_path`: Optional explicit path to a `.env` file. When `None`, discovers `.env` by walking upward from the current working directory (`find_dotenv(usecwd=True)`).
- **Behavior**:
  - If no `.env` file is found (or explicit path does not exist), returns `None` silently without raising.
  - Loads variables with `override=False` so existing shell/process environment variables always take precedence.
  - On `OSError` (e.g., unreadable file permissions), writes a single sanitized warning to `stderr` (never printing file contents or secret values) and returns `None`.
- **Returns**: Resolved `Path` of the loaded `.env` file, or `None` if no file was loaded.

### `resolve_config_dir() -> Path`

Resolves the local configuration directory with precedence:
1. `CONFIG_DIR` (if non-empty after `.strip()`, with `~` expanded)
2. `$XDG_CONFIG_HOME/bhookh` (if `XDG_CONFIG_HOME` is non-empty after `.strip()`, with `~` expanded)
3. `~/.config/bhookh`

Legacy `BHOOKH_CONFIG_DIR` is **not** read.

### `get_settings() -> BhookhSettings`

Reads runtime settings from `os.environ` using the unprefixed canonical names:
- `CONFIG_DIR` (via `resolve_config_dir()`)
- `MODEL` → default `DEFAULT_MODEL`
- `SWIGGY_MCP_URL` → default `DEFAULT_SWIGGY_MCP_URL`
- `ZOMATO_MCP_URL` → default `DEFAULT_ZOMATO_MCP_URL`
- `ZOMATO_REDIRECT_URI` → default `None`

Legacy `BHOOKH_*` variables are **not** read.

## CLI Startup Contract (`bhookh.cli.app`)

- The root Typer app registers an `@app.callback()` that invokes `load_env()` before any subcommand (`auth`, `addresses`, `compare`, `chat`) executes.
- CLI `--model` help text references `MODEL` (not `BHOOKH_MODEL`).
- Passing `--model` on `bhookh compare` or `bhookh chat` continues to override `MODEL` from both shell environment and `.env`.

## Repository Files Contract

- `.env.example` exists at repository root and is tracked by Git. It lists:
  - `GOOGLE_API_KEY`
  - `MODEL`
  - `CONFIG_DIR`
  - `XDG_CONFIG_HOME`
  - `SWIGGY_MCP_URL`
  - `ZOMATO_MCP_URL`
  - `ZOMATO_REDIRECT_URI`
- `.env` remains listed in `.gitignore` and is never committed.
- `README.md` documents `.env` setup from `.env.example` and lists the unprefixed variable names.
