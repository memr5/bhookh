# Quickstart Validation Guide: Strip Unsupported `additionalProperties`

**Feature**: `004-strip-additional-properties`
**Date**: 2026-12-19

## Prerequisites

- Virtual environment synced (`uv sync --extra dev`).
- See [data-model.md](./data-model.md) and [schema-sanitization.md](./contracts/schema-sanitization.md) for sanitization rules.

## Scenario 1: Unit Tests & Zero Warning Assertion

```bash
uv run pytest tests/unit/test_mcp_client.py -v
```

**Expected**:
- All existing and new tests in `tests/unit/test_mcp_client.py` pass, including:
  - Top-level and nested boolean/object `additionalProperties` stripped without mutating input.
  - Parameter named `"additionalProperties"` inside `properties` preserved.
  - `convert_to_genai_function_declarations()` emits zero `additionalProperties` warnings in `caplog`.

## Scenario 2: Full Project Quality Gates

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pydoclint src/
```

**Expected**:
- All tests pass with zero lint, format, type, or docstring violations.
