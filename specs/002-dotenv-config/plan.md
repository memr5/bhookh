# Implementation Plan: Dotenv Configuration Management

**Branch**: `002-dotenv-config` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Control all project and external/system environment variables (`CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, `GOOGLE_API_KEY`, and `XDG_CONFIG_HOME`) via a local `.env` file loaded automatically at CLI startup, while making a clean break from the legacy `BHOOKH_*` prefix. The implementation declares `python-dotenv` explicitly, adds a pure `load_env()` helper in `src/bhookh/config.py` invoked from the Typer root callback (`@app.callback()`) with `override=False`, ships a documented `.env.example` template, updates CLI help text and `README.md`, and ensures deterministic test isolation even when a developer has a local `.env` present.

## Technical Context

**Language/Version**: Python 3.12+
**Primary Dependencies**: `python-dotenv>=1.0.0` (new explicit dependency), `typer>=0.15.0`, `rich>=13.9.0`, `langchain>=0.3.20`, `langchain-google-genai>=2.1.0`
**Storage**: Local filesystem (`.env` / `.env.example` at project root; `tokens.json` in resolved `CONFIG_DIR`)
**Testing**: `pytest`, `pytest-asyncio`, `typer.testing.CliRunner`; quality gates: `ruff`, `ty`, `pydoclint`
**Target Platform**: Linux / macOS CLI (`uv run bhookh ...`)
**Project Type**: Single Python CLI package (`src/bhookh/`)
**Performance Goals**: Negligible startup overhead (<5 ms to locate and parse `.env`)
**Constraints**: Must never override already-set shell/process env vars (`override=False`); must never log/print secret values; must not break test isolation when a local `.env` exists; must pass `ruff`, `ty`, and `pydoclint` (Google docstring style)
**Scale/Scope**: 7 environment variables (5 unprefixed project vars + 2 external/system vars); ~6 files touched across `src/`, `tests/`, root config, and `README.md`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- No `.specify/memory/constitution.md` exists in this repository.
- Project engineering standards from `pyproject.toml` and existing codebase apply and are verified:
  - Python 3.12+, `from __future__ import annotations`, strict typing (`ty check`).
  - `ruff` rules including `S` (bandit security), `PTH` (`pathlib.Path` over `os.path`), and `D` (Google-style docstrings).
  - `pydoclint` Google-style docstring compliance for all modified/added functions in `src/`.
  - Phase 1 read-only safety untouched (no changes to MCP policy or order-blocking guards).
- **Post-Design Re-Check**: All gates PASS. No complexity or governance violations.

## Project Structure

### Documentation (this feature)

```text
specs/002-dotenv-config/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── env-contract.md  # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
.env.example                     # New tracked template listing all 7 env vars
.gitignore                       # Existing (already ignores .env)
pyproject.toml                   # Add python-dotenv>=1.0.0 to dependencies
README.md                        # Document .env setup & unprefixed variable names

src/bhookh/
├── config.py                    # Add load_env(); rename BHOOKH_* reads to unprefixed names
└── cli/
    ├── app.py                   # Add @app.callback() calling load_env() at CLI startup
    └── compare_cmd.py           # Update --model help text from BHOOKH_MODEL to MODEL

tests/
├── conftest.py                  # New autouse fixture isolating tests from developer's local .env
├── unit/
│   └── test_config.py           # New unit tests for load_env(), precedence, defaults, & clean break
└── contract/
    └── test_auth_cli.py         # Update BHOOKH_CONFIG_DIR -> CONFIG_DIR & add CLI dotenv test
```

**Structure Decision**: Single Python package layout (`src/bhookh/` + `tests/`), preserving the existing module boundaries (`config.py` owns environment loading and settings resolution; `cli/app.py` wires startup loading once via `@app.callback()`).

## Complexity Tracking

No Constitution or simplicity violations — table intentionally omitted.
