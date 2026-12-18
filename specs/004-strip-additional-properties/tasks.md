# Tasks: Strip Unsupported `additionalProperties` from MCP Tool Schemas

**Input**: Design documents from `/specs/004-strip-additional-properties/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/schema-sanitization.md`, `quickstart.md`

**Tests**: Unit tests in `tests/unit/test_mcp_client.py` are included to verify `additionalProperties` stripping, `properties`-map key preservation, and zero `langchain_google_genai` warnings via `caplog`.

**Organization**: Tasks are organized by user story (`US1`) with a final verification phase.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`)
- Exact file paths are included in every task description

---

## Phase 1: Setup & Foundational

**Purpose**: No new dependencies or structural setup required; existing `src/bhookh/mcp/client.py` and `tests/unit/test_mcp_client.py` are already in place.

---

## Phase 2: User Story 1 - Clean Tool Schema Sanitization Without `additionalProperties` Warnings (Priority: P1) 🎯 MVP

**Goal**: Recursively strip schema-level `additionalProperties` keywords from copied MCP tool JSON schemas while preserving parameter names inside `properties` maps and all existing sanitization behaviors, eliminating `Key 'additionalProperties' is not supported in schema, ignoring` warnings.

**Independent Test**: Run `uv run pytest tests/unit/test_mcp_client.py -v` and confirm all existing and new tests pass with zero `additionalProperties` warnings in `caplog`.

### Implementation for User Story 1

- [X] T001 [US1] Update `_sanitize_schema_node()` and `sanitize_tool_json_schema()` docstring in `src/bhookh/mcp/client.py` to strip schema-level `additionalProperties` recursively and iterate `properties` values without treating the `properties` map as a schema node, per `data-model.md` (`MCPToolSchema.additionalProperties`, `MCPToolSchema.properties`, `MCPToolSchema.enum`, `MCPToolSchema.anyOf`, `MCPToolSchema.oneOf`) and `contracts/schema-sanitization.md`
- [X] T002 [US1] Add unit tests in `tests/unit/test_mcp_client.py` verifying top-level and nested boolean/object `additionalProperties` removal without mutating input, preservation of a parameter named `"additionalProperties"` inside `properties`, and zero `additionalProperties` warnings in `caplog` when calling `convert_to_genai_function_declarations()`

**Checkpoint**: User Story 1 is functional and independently testable.

---

## Phase 3: Polish & Cross-Cutting Concerns

**Purpose**: Verify full project quality gates and quickstart validation scenarios

- [X] T003 Run validation scenarios from `specs/004-strip-additional-properties/quickstart.md` and full quality gates (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, `uv run pydoclint src/`)

---

## Dependencies & Execution Order

- **User Story 1 (Phase 2)**: `T001` (`src/bhookh/mcp/client.py`) → `T002` (`tests/unit/test_mcp_client.py`)
- **Polish (Phase 3)**: `T003` after `T001` and `T002`

## Implementation Strategy

- **MVP**: Complete `T001` → `T002` → `T003` sequentially (2 small files, ~40 lines total).
