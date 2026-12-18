# Research: Dotenv Configuration Management

**Feature**: `002-dotenv-config` | **Date**: 2026-12-18

## Decision 1: `.env` Parsing and Environment Population Library

- **Decision**: Declare `python-dotenv>=1.0.0` explicitly in `pyproject.toml` `[project.dependencies]` and load `.env` using `dotenv.load_dotenv(dotenv_path, override=False)` with `dotenv.find_dotenv(usecwd=True)`.
- **Rationale**:
  - `python-dotenv` is already present in the project's virtual environment as a transitive dependency, so declaring it explicitly adds zero new transitive footprint while avoiding fragile undeclared-import reliance.
  - Calling `load_dotenv(..., override=False)` populates `os.environ` directly for unset keys, which automatically makes third-party provider keys (`GOOGLE_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, etc.) available to `langchain` / `langchain-google-genai` without custom plumbing (FR-006).
  - `override=False` guarantees that shell/process environment variables always take precedence over `.env` values (FR-003).
  - `find_dotenv(usecwd=True)` walks upward from the current working directory so invoking `bhookh` from a subdirectory still discovers the project `.env`, and returns `""` cleanly when no `.env` exists (FR-005).
- **Alternatives considered**:
  - `pydantic-settings` (`BaseSettings`): Provides typed settings loading, but does not export non-model keys (like `GOOGLE_API_KEY`) into `os.environ` for downstream LangChain SDKs; also heavier than needed for a 6-field frozen dataclass (`BhookhSettings`).
  - Hand-rolled `.env` parser: Avoids a dependency, but is prone to subtle bugs with quoted values, inline `#` comments, `export KEY=VAL` lines, and escape sequences.

## Decision 2: Startup Loading Hook & Test Isolation

- **Decision**: Expose a dedicated `load_env(dotenv_path: Path | None = None) -> Path | None` helper in `src/bhookh/config.py` and invoke it once inside a root `@app.callback()` in `src/bhookh/cli/app.py`. Do **not** call `load_env()` at module import time.
- **Rationale**:
  - Running `load_env()` in the Typer root callback guarantees every CLI subcommand (`auth`, `addresses`, `compare`, `chat`) loads `.env` before calling `get_settings()` or initializing LangChain models (FR-001).
  - Avoiding import-time side effects keeps `bhookh.config` pure and makes unit tests completely deterministic even if a developer has a local `.env` in the repository root (SC-005).
  - Adding a `tests/conftest.py` autouse fixture that stubs `bhookh.cli.app.load_env` (opt-out via marker or direct call in dedicated dotenv tests) prevents CLI contract tests using `CliRunner` from accidentally reading a developer's personal `.env`.
- **Alternatives considered**:
  - Calling `load_dotenv()` inside `get_settings()`: Runs repeatedly on every settings read and would still miss commands or code paths that read `GOOGLE_API_KEY` before `get_settings()`.
  - Calling `load_dotenv()` at module import time in `src/bhookh/__init__.py` or `config.py`: Pollutes `os.environ` during pytest collection and breaks test isolation when a local `.env` exists.

## Decision 3: Empty Values, Error Handling, and Secret Safety

- **Decision**: Keep existing `.strip() or DEFAULT_*` normalization in `resolve_config_dir()` and `get_settings()`, and guard `load_env()` against `OSError` / permission errors by logging a sanitized warning to `stderr` (filename + error reason only, never file contents).
- **Rationale**:
  - `python-dotenv` sets `KEY=""` in `os.environ` for empty entries (`ZOMATO_REDIRECT_URI=`). Because `config.py` checks `os.environ.get(...).strip()`, empty or whitespace-only values naturally fall back to built-in defaults (FR-004).
  - Catching `OSError` prevents crashes on unreadable `.env` files while never exposing secret values in tracebacks or stderr output (FR-010).
- **Alternatives considered**:
  - Stripping empty keys from `os.environ` manually: Unnecessary for `bhookh` settings because `.strip()` already treats empty strings as unset; for `GOOGLE_API_KEY=`, leaving it empty/unset produces the normal missing-key error from the provider SDK without leaking anything.

## Decision 4: Clean Break from Legacy `BHOOKH_*` Variable Names

- **Decision**: Replace all `BHOOKH_*` variable names with their unprefixed equivalents (`CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`) across `src/bhookh/config.py`, `src/bhookh/cli/compare_cmd.py`, `tests/contract/test_auth_cli.py`, and `README.md`, with no fallback to legacy names.
- **Rationale**: Explicitly decided in `/speckit-clarify` (Option A — Clean break). Eliminates dual-name precedence ambiguity and keeps `.env.example`, CLI help text, and code concise.
- **Alternatives considered**:
  - Deprecated or silent fallback to `BHOOKH_*`: Rejected by user in favor of a clean break.
