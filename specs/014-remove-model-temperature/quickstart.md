# Quickstart Validation: Remove Model Temperature Setting

**Feature**: `014-remove-model-temperature`

## Prerequisites

- Operate inside the isolated feature worktree on branch `014-remove-model-temperature`.
- Python 3.12+ environment synced via `uv`.

## 1. Targeted Verification (TDD Red → Green)

Run the unit and integration tests covering `build_default_model`:

```bash
uv run pytest tests/unit/test_config.py -k "build_default_model"
uv run pytest tests/integration/test_comparator_graph.py -k "build_default_model"
```

**Expected outcomes**:
- **Before production edit (Red)**: Updated tests fail because `build_default_model()` still passes `temperature=0` to `init_chat_model`.
- **After production edit (Green)**: All targeted tests pass, confirming:
  - Default model with explicit provider API key calls `init_chat_model(chosen, api_key=api_key)` with no `temperature` kwarg.
  - Default model with ambient credentials calls `init_chat_model(chosen)` with no `temperature` kwarg and no `api_key` kwarg.
  - Explicit `model_name` override resolves the matching provider's API key (or omits it when unset) and passes no `temperature` kwarg.

## 2. Full Quality Gates

Run all five mandatory repository quality gates inside the worktree:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

**Expected outcomes**:
- 100% of automated tests pass with zero temperature-related warnings.
- Zero lint, formatting, type-checking, or docstring errors.

## 3. Codebase Hygiene Check

Verify no residual `temperature` parameter remains in `src/`:

```bash
grep -rn "temperature" src/
```

**Expected outcome**: No matches (exit code 1).
