# Implementation Plan: Strip Unsupported `additionalProperties` from MCP Tool Schemas

**Branch**: `004-strip-additional-properties` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

Extend `_sanitize_schema_node()` in `src/bhookh/mcp/client.py` to strip schema-level `"additionalProperties"` keys recursively (both boolean and object-valued) while recursing into `"properties"` values without treating the `"properties"` map itself as a schema node. Add unit tests in `tests/unit/test_mcp_client.py` verifying immutability, deep stripping, parameter-name safety, and zero `langchain_google_genai` `additionalProperties` warnings during `convert_to_genai_function_declarations()`.

## Technical Context

**Language/Version**: Python 3.12+
**Primary Dependencies**: `langchain-core`, `langchain-google-genai`, `langchain-mcp-adapters`, `mcp` (no new dependencies)
**Storage**: N/A (in-memory dict transformation)
**Testing**: `pytest>=8.3.5`, `pytest-asyncio>=0.26.0`, `ruff`, `ty`, `pydoclint`
**Target Platform**: Linux / macOS CLI environment
**Project Type**: CLI application (`bhookh`)
**Performance Goals**: Negligible overhead (recursive in-memory dict walk on tool load)
**Constraints**: Non-mutating deep copy; preserve all existing sanitization rules and legitimate property names
**Scale/Scope**: 2 files (`src/bhookh/mcp/client.py` and `tests/unit/test_mcp_client.py`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- No `.specify/memory/constitution.md` file exists in this repository; standard project quality gates from `pyproject.toml` apply (`ruff check`, `ruff format`, `ty check`, `pydoclint src/`, `pytest`).
- **Pre-Design Check**: Pass — small, targeted enhancement to an existing sanitizer function with zero new dependencies.
- **Post-Design Check**: Pass — handles the `"properties"` map edge case cleanly, preserves public signatures, and is fully unit-testable with `caplog`.

## Project Structure

### Documentation (this feature)

```text
specs/004-strip-additional-properties/
├── plan.md                          # This file (/speckit-plan command output)
├── research.md                      # Phase 0 output (/speckit-plan command)
├── data-model.md                    # Phase 1 output (/speckit-plan command)
├── quickstart.md                    # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── schema-sanitization.md       # Phase 1 output (/speckit-plan command)
└── tasks.md                         # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
src/bhookh/
└── mcp/
    └── client.py                    # Strip schema-level additionalProperties in _sanitize_schema_node() and update docstring

tests/
└── unit/
    └── test_mcp_client.py           # Add unit tests for additionalProperties stripping, properties-key safety, and zero caplog warnings
```

**Structure Decision**: Existing single-package layout is preserved; all changes stay within `src/bhookh/mcp/client.py` and `tests/unit/test_mcp_client.py`.

## Complexity Tracking

No constitution violations or extra complexity introduced.
