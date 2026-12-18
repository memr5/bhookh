# Quickstart Validation Guide: Dotenv Configuration Management

**Feature**: `002-dotenv-config` | **Date**: 2026-12-18

Use these scenarios to validate the feature end-to-end after implementation. See [contracts/env-contract.md](./contracts/env-contract.md) and [data-model.md](./data-model.md) for variable definitions and precedence rules.

## Prerequisites

- Dependencies synced via `uv sync --all-extras`
- Clean shell with no `CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, or `GOOGLE_API_KEY` exported

## Scenario 1: Configure via `.env.example` → `.env`

```bash
cp .env.example .env
# Edit .env to set CONFIG_DIR=/tmp/bhookh-test-config (and optionally GOOGLE_API_KEY)
git status --short
```

**Expected**:
- `.env` does **not** appear in `git status` (ignored by `.gitignore`).
- `.env.example` lists all 7 supported variables with defaults/placeholders.

## Scenario 2: Automatic Loading on CLI Startup

```bash
uv run bhookh auth status --offline --json
```

**Expected**:
- Command resolves `CONFIG_DIR` from `.env` (no `export` needed) and checks `/tmp/bhookh-test-config/tokens.json`.
- Running from a subdirectory (e.g., `cd src && uv run bhookh auth status --offline --json`) discovers the same project `.env`.

## Scenario 3: Precedence (CLI Flag > Shell Env > `.env` > Default)

```bash
# Shell env overrides .env
CONFIG_DIR=/tmp/bhookh-override uv run bhookh auth status --offline --json
```

**Expected**:
- The shell-provided `CONFIG_DIR` overrides the value in `.env` without modifying `.env`.
- Legacy `BHOOKH_CONFIG_DIR` is ignored (clean break).

## Scenario 4: Missing `.env` Graceful Fallback

```bash
rm -f .env
uv run bhookh auth status --offline --json
```

**Expected**:
- Starts cleanly with zero errors or warnings and uses built-in defaults (`~/.config/bhookh`).

## Scenario 5: Quality Gates & Test Isolation

```bash
uv run pytest
uv run ruff check src tests
uv run ty check
uv run pydoclint src
```

**Expected**:
- All unit, contract, and integration tests pass both with and without a local `.env` file in the repository root.
- `ruff`, `ty`, and `pydoclint` pass with zero errors.
