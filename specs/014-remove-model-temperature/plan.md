# Implementation Plan: Remove Model Temperature Setting

**Branch**: `014-remove-model-temperature` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Remove the hardcoded `temperature=0` keyword argument from `build_default_model()` in `src/bhookh/agent/nodes.py` so `langchain.chat_models.init_chat_model` is invoked with only the resolved model identifier and (when configured) `api_key`. Update and expand deterministic offline tests in `tests/unit/test_config.py` and `tests/integration/test_comparator_graph.py` first (TDD) to verify `temperature` is omitted for default models, custom `model_name` overrides, explicit provider credentials, and ambient environment credentials without introducing any new configuration options or regressions.

## Technical Context

**Language/Version**: Python 3.12+
**Primary Dependencies**: `langchain>=0.3.20` (`init_chat_model`), `langgraph>=0.3.10`, `pydantic>=2.10.0`, `pydantic-settings>=2.10.0`, `typer>=0.15.0`, `rich>=13.9.0` (zero new dependencies)
**Storage**: N/A (no storage or schema changes)
**Testing**: `pytest` + `pytest-asyncio` (offline-safe, mocked `init_chat_model`, isolated from `.env` and local token stores)
**Target Platform**: Linux / macOS CLI and local web server
**Project Type**: Single Python package (`src/bhookh`) with CLI and local web UI
**Performance Goals**: N/A (no latency or throughput impact; removes a single static kwarg)
**Constraints**: Must not introduce any new user-facing temperature option/flag/fallback (FR-005); must preserve existing model selection and `provider_api_key()` credential resolution (FR-004); must pass all five static and test quality gates
**Scale/Scope**: 1 production function (`src/bhookh/agent/nodes.py::build_default_model`) and 2 existing test modules (`tests/unit/test_config.py`, `tests/integration/test_comparator_graph.py`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Research Status | Post-Design Status | Verification |
|-----------|--------------------|--------------------|--------------|
| I. Simplicity First | PASS | PASS | Direct deletion of `temperature=0` at the single model factory; no new flags, fallbacks, or abstractions (satisfies FR-005). |
| II. Explicit Over Implicit & Fail-Fast | PASS | PASS | `build_default_model()` remains the single source of truth for chat model instantiation, passing only explicit `api_key` when resolved and deferring sampling defaults to the provider. |
| III. Strict Read-Only Safety & Secret Hygiene | PASS | PASS | Read-only MCP tool filtering and `SecretStr` API key handling in `BhookhSettings` are untouched. |
| IV. Clean Layering & Modular Maintainability | PASS | PASS | Change is confined to `src/bhookh/agent/nodes.py`; core `agent/` package remains UI-agnostic with no `cli/` imports. |
| V. Test-First (TDD) & Deterministic Testing | PASS | PASS | Offline, `.env`-isolated unit and integration tests mocking `init_chat_model` are updated and observed failing (Red) before editing `nodes.py` (Green). |
| VI. Static Code Quality & Documentation Discipline | PASS | PASS | Existing Python 3.12+ type annotations and Google-style docstring on `build_default_model()` remain compliant with `ruff`, `ty`, and `pydoclint`. |

## Project Structure

### Documentation (this feature)

```text
specs/014-remove-model-temperature/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── quickstart.md        # Phase 1 validation guide (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command)
```

*Note*: `data-model.md` and `contracts/` are intentionally omitted per Constitution Principle I (Simplicity First) because this feature introduces no new or modified data entities, CLI flags, HTTP endpoints, or external interface contracts.

### Source Code (repository root)

```text
src/
└── bhookh/
    └── agent/
        └── nodes.py                         # build_default_model(): remove temperature=0

tests/
├── unit/
│   └── test_config.py                       # Update build_default_model API key & no-temperature assertions
└── integration/
    └── test_comparator_graph.py             # Rename/update build_default_model tests (default, ambient, override)
```

**Structure Decision**: Existing single-package `src/` layout is preserved unchanged. All production edits are isolated to `src/bhookh/agent/nodes.py` and all test updates to the two existing test modules that exercise `build_default_model()`.

## Complexity Tracking

No Constitution violations — no complexity exemptions required.
