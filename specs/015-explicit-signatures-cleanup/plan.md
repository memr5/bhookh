# Implementation Plan: Explicit Signatures & Fail-Fast Contract Cleanup

**Branch**: `015-explicit-signatures-cleanup` | **Date**: 2026-12-22 | **Spec**: [spec.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/spec.md)

**Input**: Feature specification from `specs/015-explicit-signatures-cleanup/spec.md`

## Summary

Harden internal function, method, and class signatures across `src/bhookh/` to comply with Constitution v1.1.0:
- Make caller-owned dependencies (`BhookhSettings`, `Console`, `Path`, `CartSnapshot`, `StatusProvider`, `model_name`) required parameters resolved once at CLI/web entrypoints—removing lazy `x or get_default()` fallbacks.
- Remove all test-only optional parameters/DI hooks (`llm`, `query_parser`, `swiggy_fetcher`, `zomato_fetcher`, `fetcher`, `graph_builder`, `auth_service` on `create_web_app`, `overrides`, `path`, `manual_prompt_fn`, `prompt_fn`) from production signatures and update tests to pass required inputs or patch real module boundaries via `monkeypatch.setattr`.
- Delete unused optional parameters (`timeout_seconds`, `timeout` on OAuth builder, `title` on `render_saved_addresses`, `path` on `LoopbackCallbackServer`), dead "default-off" compatibility flags (`apply_worker_overrides=False`, untracked `make_swiggy_interceptor(snapshot=None)`, module-level `swiggy_structured_content_interceptor`), and `provider_api_key`'s unused `None` default.
- Split mode-multiplexing `build_oauth_provider` into `build_interactive_oauth_provider` and `build_non_interactive_oauth_provider`.
- Preserve 100% of end-user CLI flags, HTTP/SSE contracts, read-only safety guarantees, secret hygiene, platform fault isolation, and genuine domain optionality.

## Technical Context

**Language/Version**: Python 3.12+ (managed with `uv`)
**Primary Dependencies**: `pydantic>=2.10.0`, `pydantic-settings>=2.10.0`, `typer>=0.15.0`, `rich>=13.9.0`, `starlette>=0.46.0`, `sse-starlette>=2.2.0`, `uvicorn>=0.34.0`, `langgraph>=0.3.10`, `langchain>=0.3.20`, `mcp>=1.9.0`, `httpx>=0.28.1` (zero new dependencies)
**Storage**: Local `0600` JSON token file (`tokens.json`) resolved from `BhookhSettings.tokens_path`; in-memory `SessionStatusCache`
**Testing**: `pytest` + `pytest-asyncio` (offline-safe, isolated from `.env` and local token stores via `conftest.py`)
**Target Platform**: Linux/macOS CLI (`bhookh`) and local PWA server (`bhookh serve`)
**Project Type**: Python `src/`-layout CLI + local Starlette ASGI web application
**Performance Goals**: No runtime regression; slight reduction in per-call branching overhead
**Constraints**: Zero breaking changes to CLI commands/flags, JSON output, HTTP endpoints, SSE frames, `.env` keys, or read-only MCP safety policy
**Scale/Scope**: 13 source modules under `src/bhookh/` and their corresponding unit, contract, and integration test modules under `tests/`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Evidence |
| --- | --- | --- |
| I. Simplicity First (KISS & YAGNI) | PASS | Deletes default-off flags, dead interceptor path, unused params, and mode-multiplexing boolean; adds zero abstractions or new dependencies. |
| II. Explicit Over Implicit & Fail-Fast | PASS | Every internal caller-owned dependency becomes required; lazy `x or get_default()` fallbacks removed; global settings resolved only at composition roots (`cli/*`, `web/app.py` via caller). |
| III. Strict Read-Only Safety & Secret Hygiene | PASS | Tool filtering policy, `0600`/`0700` atomic token writes, `Decimal` math, and secret redaction remain untouched. |
| IV. Clean Layering & Modular Maintainability | PASS | Core packages remain UI-agnostic; dead code, unused params, and dead branches removed. |
| V. Test-First (TDD) & Deterministic Testing | PASS | Test-only optional params removed from prod signatures; tests pass required deps or use `monkeypatch.setattr` at real module boundaries; offline/env isolation preserved. |
| VI. Static Code Quality & Documentation | PASS | All updated Google-style docstrings, type annotations, formatting, and lint checks verified via `ruff`, `ty`, `pydoclint`, and `pytest`. |

**Post-design re-check**: PASS. All genuine remaining optional parameters are explicitly cataloged and justified in the Complexity Tracking table below.

## Project Structure

### Documentation (this feature)

```text
specs/015-explicit-signatures-cleanup/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── internal-signatures.md
├── checklists/
│   └── requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
src/bhookh/
├── config.py                  # Require model_name in provider_api_key
├── cli/
│   ├── auth_cmd.py            # Composition root: resolve get_settings(), pass explicit args
│   ├── compare_cmd.py         # Composition root: resolve get_settings()/model, pass explicit args
│   ├── serve_cmd.py           # Composition root: resolve get_settings()/model, pass to create_web_app
│   └── render.py              # Require console (and title on render_auth_reports); drop unused title
├── auth/
│   ├── models.py              # Require settings in get_platform_endpoint_config
│   ├── storage.py             # Require tokens_path in FileTokenStorage; keep optional redirect_uri_used
│   ├── callback.py            # Drop prompt_fn in prompt_manual_callback & unused path in LoopbackCallbackServer
│   ├── provider.py            # Split into interactive / non-interactive builders; drop unused timeout
│   └── service.py             # Require settings; drop manual_prompt_fn; require login/status args
├── mcp/
│   ├── overrides.py           # Drop test-only path param from load_tool_overrides
│   ├── client.py              # Require snapshot, settings; always apply overrides; drop overrides/timeout_seconds
│   └── addresses.py           # Require index_offset in _parse_page_result; keep domain defaults
├── agent/
│   ├── middleware.py          # Require cart_snapshot in TokenReductionMiddleware
│   ├── nodes.py               # Require model_name, settings; drop llm/query_parser/fetcher
│   └── graph.py               # Require model_name, settings, address_override; drop test-only hooks
└── web/
    ├── cache.py               # Require auth_service; tighten StatusProvider.status
    ├── streaming.py           # Require model_name, settings; drop graph_builder
    └── app.py                 # Require settings, model_name; drop auth_service, graph_builder

tests/
├── unit/
│   ├── test_config.py
│   ├── test_auth_service.py
│   ├── test_callback_server.py
│   ├── test_mcp_overrides.py
│   ├── test_mcp_client.py
│   ├── test_agent_middleware.py
│   ├── test_web_cache.py
│   └── test_web_streaming.py
├── contract/
│   ├── test_auth_cli.py
│   ├── test_compare_cli.py
│   ├── test_serve_cli.py
│   └── test_web_api.py
└── integration/
    └── test_comparator_graph.py
```

**Structure Decision**: Refactor existing modules in place—no new modules, packages, or helper layers added.

## Complexity Tracking

Only genuine boundary/domain optional parameters remain after cleanup, documented here per Constitution v1.1.0 Quality Gates:

| Remaining Optional Parameter | Location | Why Needed | Simpler Alternative Rejected Because |
| --- | --- | --- | --- |
| Typer CLI flags (`--address`, `--model`, `--json`, `--offline`, `--no-browser`, `--redirect-uri`, `--manual`, `--port`, `--skip-verify`, `--host`, `--port`, `platform`) | `cli/auth_cmd.py`, `cli/compare_cmd.py`, `cli/serve_cmd.py` | User-facing CLI interface contracts (FR-008, FR-011). | Removing defaults breaks CLI UX contract. |
| `address_hint: str | None = None` | `mcp/addresses.py:resolve_delivery_location` | Domain rule: omit hint to select default saved address. | Requiring callers to pre-select defeats the resolver's purpose. |
| `max_pages: int = MAX_ADDRESS_PAGES` | `mcp/addresses.py:fetch_saved_addresses` | Documented pagination safety cap. | Keeping cap explicit prevents unbounded loops while allowing internal default. |
| `port: int | None = None` | `auth/callback.py:LoopbackCallbackServer.__init__` | Ephemeral free-port selection when `--port` is omitted. | Splitting into two classes would duplicate server lifecycle code for one line. |
| `timeout: float = 300.0` | `auth/callback.py:LoopbackCallbackServer.wait_for_callback` | Documented OAuth browser callback wait timeout. | Callers always use 300s unless explicitly testing timeout expiry. |
| `redirect_uri_used: str | None = None` | `auth/storage.py:FileTokenStorage.__init__` | Only recorded during interactive login writes; read-only callers do not have a redirect URI to record. | Splitting read-only vs read-write storage subclasses adds unnecessary hierarchy. |
