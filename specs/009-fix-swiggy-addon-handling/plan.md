# Implementation Plan: Fix Customizable Item Cart Lookup on Swiggy

**Branch**: `009-fix-swiggy-addon-handling` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

**Note**: Synced with the final implemented and live-verified solution. A prompting-only variant was tried first and failed live on Subway BMT; the Swiggy `structuredContent` interceptor approach succeeded live (2/2 runs).

## Summary

For customizable Swiggy items like Subway's `"BMT"`, the MCP server omits `minAddons`/`maxAddons` from `search_menu`'s plain-text output and hides cart-rejection errors (`statusCode: 1`, `errorCodes: ["INVALID_ADDON"]`, `successful: false`) inside `structuredContent` while returning `"Cart updated.\nCart is empty."` with `isError: False`. Because `langchain-mcp-adapters` only passes `ToolMessage.content` (not `ToolMessage.artifact`) to the LLM, the worker fails to send mandatory addons and misclassifies the rejection as `out_of_stock`.

This fix adds:
1. A small, Swiggy-only `ToolCallInterceptor` (`swiggy_structured_content_interceptor`) registered via `load_mcp_tools(..., tool_interceptors=...)` in `src/bhookh/mcp/client.py`:
   - Appends a compact customization-requirement summary (`inStock`, `groupId`, `groupName`, `min`, `max`, `[REQUIRED]` / `[optional]`) from `search_menu`'s `structuredContent` to the tool's text output.
   - Converts failed `update_food_cart` responses (detected via `successful is False`, non-zero `statusCode`, or non-empty `errorCodes` in `structuredContent`) into `CallToolResult(isError=True)` with an explicit rejection message and `INVALID_ADDON` hint.
2. Focused guidance in `_PLATFORM_WORKER_SYSTEM_PROMPT` (`src/bhookh/agent/nodes.py`) instructing the worker to satisfy all `[REQUIRED]` (`min >= 1`) addon groups matching the selected variant (double-escaped `{{group_id, choice_id}}` for `str.format()`) and to report `platform_error` rather than `out_of_stock` on cart-validation rejections for `inStock: 1` items.

## Technical Context

**Language/Version**: Python 3.12+

**Primary Dependencies**: `langchain-mcp-adapters` (existing — `ToolCallInterceptor`, `load_mcp_tools`), `mcp` (existing — `CallToolResult`, `TextContent`), `pydantic` v2 (existing), `langgraph` / `langchain` (existing). **No new third-party dependencies.**

**Storage**: N/A (stateless per-call transformation)

**Testing**: `pytest` + `pytest-asyncio` (offline-safe unit and integration tests)

**Target Platform**: Linux / macOS CLI & PWA backend (`bhookh`)

**Project Type**: Python CLI + FastAPI PWA backend (`src/` layout)

**Performance Goals**: Negligible overhead (in-memory Pydantic parsing of existing `structuredContent`, <1ms per tool call).

**Constraints**: Strict Phase 1 read-only safety; Swiggy-only interceptor registration (Zomato untouched).

**Scale/Scope**: 2 source files (`src/bhookh/mcp/client.py`, `src/bhookh/agent/nodes.py`) + 2 test files (`tests/unit/test_mcp_client.py`, `tests/integration/test_comparator_graph.py`).

## Constitution Check

| Principle | Status | Verification |
|-----------|--------|--------------|
| I. Simplicity First | PASS | Uses native `load_mcp_tools(tool_interceptors=...)` hook; no new dependencies or abstractions. |
| II. Explicit Over Implicit & Fail-Fast | PASS | Parses Swiggy `structuredContent` explicitly via Pydantic v2 models; surfaces hidden cart failures as `isError=True`. |
| III. Strict Read-Only Safety & Secret Hygiene | PASS | `filter_allowed_tools` remains unchanged and deny-first; no tokens/secrets logged. |
| IV. Clean Layering & Modular Maintainability | PASS | MCP payload normalization stays in `src/bhookh/mcp/client.py`; prompt rules stay in `src/bhookh/agent/nodes.py`. |
| V. Test-First (TDD) & Deterministic Testing | PASS | Offline unit + integration tests cover interceptor behavior, Swiggy-only registration, and prompt formatting. |
| VI. Static Code Quality & Documentation Discipline | PASS | `pytest`, `ruff check`, `ruff format --check`, `ty check`, and `pydoclint src` all pass. |

## Project Structure

```text
specs/009-fix-swiggy-addon-handling/
├── spec.md                              # Feature specification (synced)
├── plan.md                              # This file
├── research.md                          # Root-cause trace & evaluation of prompt-only vs interceptor
├── data-model.md                        # Internal Pydantic v2 boundary models
├── contracts/
│   └── swiggy-mcp-interceptor.md        # Interceptor behavior contract
├── checklists/
│   └── requirements.md                  # 16/16 passing
├── quickstart.md                        # Validation guide
└── tasks.md                             # Completed task list
```

## Complexity Tracking

No constitution violations to justify.
