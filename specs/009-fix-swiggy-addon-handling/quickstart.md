# Quickstart Validation: Fix Customizable Item Cart Lookup on Swiggy

**Feature**: `009-fix-swiggy-addon-handling` | **Date**: 2026-12-21

## 1. Automated Quality Gates (Offline)

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

**Expected outcome**: All 169 tests pass; `ruff`, `ty`, and `pydoclint` exit 0.

## 2. Live End-to-End Verification

```bash
uv run bhookh compare "I want a BMT from Subway" --json
```

**Expected outcome**:
- Swiggy returns `status: "available"` for Subway (`B.m.t Sandwich [15cm]`) with a complete landed-cost breakdown.
- Zomato returns `status: "available"` independently.
