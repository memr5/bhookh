---

description: "Task list for fixing customizable item cart lookup on Swiggy"
---

# Tasks: Fix Customizable Item Cart Lookup on Swiggy

**Input**: Design documents from `specs/009-fix-swiggy-addon-handling/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/swiggy-mcp-interceptor.md](./contracts/swiggy-mcp-interceptor.md), [quickstart.md](./quickstart.md)

## Phase 1: Foundational

- [X] T001 Define Pydantic v2 boundary models (`extra="ignore"`) in `src/bhookh/mcp/client.py` per [data-model.md](./data-model.md): `_AddonGroupConstraint`, `_MenuItemCustomization`, and `_CartErrorPayload`.

## Phase 2: User Stories 1 & 3 — Surface Customization Rules & Guide Addon Selection

- [X] T002 [P] [US3] Add offline unit tests in `tests/unit/test_mcp_client.py` for `search_menu` customization enrichment and Swiggy-only interceptor registration.
- [X] T003 [US3] Implement `search_menu` enrichment in `swiggy_structured_content_interceptor` and wire it into `load_mcp_tools(..., tool_interceptors=...)` only for `Platform.SWIGGY` in `src/bhookh/mcp/client.py`.
- [X] T004 [P] [US1] Update `_PLATFORM_WORKER_SYSTEM_PROMPT` in `src/bhookh/agent/nodes.py` to satisfy `[REQUIRED]` (`min >= 1`) addon groups (escaped `{{group_id, choice_id}}`, user preferences first, then ₹0 defaults).

## Phase 3: User Story 2 — Surface Cart Rejection Errors & Classify Accurately

- [X] T005 [P] [US2] Add offline unit tests in `tests/unit/test_mcp_client.py` for `update_food_cart` failure rewriting (`isError=True` + `INVALID_ADDON` hint) and pass-through behavior.
- [X] T006 [US2] Implement `update_food_cart` failure detection and `CallToolResult(isError=True)` rewriting in `src/bhookh/mcp/client.py`.
- [X] T007 [US2] Update `_PLATFORM_WORKER_SYSTEM_PROMPT` in `src/bhookh/agent/nodes.py` to report `platform_error` (not `out_of_stock`) on `INVALID_ADDON` / cart rejections for `inStock: 1` items, and add prompt-formatting integration test in `tests/integration/test_comparator_graph.py`.

## Phase 4: Verification

- [X] T008 Run all offline quality gates (`pytest`, `ruff check`, `ruff format --check`, `ty check`, `pydoclint src`) — all passed (169/169 tests).
- [X] T009 Verify live end-to-end with `uv run bhookh compare "I want a BMT from Subway" --json` — Swiggy returned `status: "available"` (`₹213.00` with `FLAT150`), Zomato returned `status: "available"` (`₹305.00`).
