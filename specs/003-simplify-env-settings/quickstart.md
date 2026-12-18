# Quickstart Validation Guide: Simplified Environment Settings Loading

**Feature**: `003-simplify-env-settings`
**Date**: 2026-12-18

## Prerequisites

- Dependencies synced with `uv sync --extra dev` (includes `pydantic-settings`).
- Reference the [data model](./data-model.md) and [configuration contract](./contracts/config-interface.md) for field defaults and precedence rules.

## Scenario 1: Load Settings from CWD `.env`

```bash
tmpdir=$(mktemp -d)
cat <<'EOF' > "$tmpdir/.env"
CONFIG_DIR=~/bhookh-test-cfg
MODEL=openai:gpt-4o-mini
SWIGGY_MCP_URL=https://custom.swiggy.example/mcp
ZOMATO_MCP_URL=https://custom.zomato.example/mcp
ZOMATO_REDIRECT_URI=http://127.0.0.1:9999/callback
GOOGLE_API_KEY=test-secret-key
EOF

(cd "$tmpdir" && env -u CONFIG_DIR -u XDG_CONFIG_HOME -u MODEL -u SWIGGY_MCP_URL -u ZOMATO_MCP_URL -u ZOMATO_REDIRECT_URI -u GOOGLE_API_KEY \
  uv run python -c "from bhookh.config import get_settings; s = get_settings(); print(s); print(s.tokens_path)")
```

**Expected**:
- All settings match the `.env` values with `~` expanded in `config_dir` and `tokens_path == config_dir / "tokens.json"`.
- `GOOGLE_API_KEY` is masked as `**********` in printed output, while `s.provider_api_key("google_genai:gemini-2.5-flash")` returns `"test-secret-key"`.

## Scenario 2: Parent `.env` Is Ignored (No Fallback Traversal)

```bash
mkdir -p "$tmpdir/subdir"
(cd "$tmpdir/subdir" && env -u MODEL uv run python -c "from bhookh.config import get_settings; print(get_settings().model)")
```

**Expected**:
- Prints `google_genai:gemini-2.5-flash` (built-in default), confirming the parent directory's `.env` was not loaded.

## Scenario 3: Shell Environment Overrides `.env`

```bash
(cd "$tmpdir" && MODEL=anthropic:claude-3-5-sonnet uv run python -c "from bhookh.config import get_settings; print(get_settings().model)")
```

**Expected**:
- Prints `anthropic:claude-3-5-sonnet`.

## Scenario 4: Full Automated Quality Gates

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pydoclint src/
```

**Expected**:
- 100% of tests pass deterministically (even when a `.env` file exists in the repository root), with zero lint, format, type, or docstring errors.
