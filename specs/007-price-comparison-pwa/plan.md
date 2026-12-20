# Implementation Plan: Mobile-First Price Comparison Web App

**Branch**: `007-price-comparison-pwa` | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

## Summary

Add a mobile-first, installable Progressive Web App (PWA) for comparing food delivery prices across Swiggy Food and Zomato, launched via `bhookh serve`. The backend adds a thin `src/bhookh/web/` layer powered by Starlette + Uvicorn + `sse-starlette` (already installed in `.venv` as transitive dependencies of the `mcp` SDK) that streams live LangGraph node progress over SSE (`POST /api/compare`) and caches session-scoped auth/address status in memory (`GET /api/status`, `POST /api/status/refresh`). The frontend is a zero-build, Swiggy-inspired vanilla HTML/CSS/ES-Module PWA served directly from `src/bhookh/web/static/` with centered phone-width desktop preview, edge-to-edge mobile layout, bottom-sheet bill breakdown drawer, `localStorage` recent searches, and an offline-safe static-shell Service Worker.

## Technical Context

**Language/Version**: Python 3.12+ (backend/CLI); Vanilla HTML5 / CSS3 / ES2022 JavaScript (frontend, zero build step)

**Primary Dependencies**:
- Existing: `pydantic>=2.10.0`, `pydantic-settings>=2.10.0`, `typer>=0.15.0`, `rich>=13.9.0`, `langgraph>=0.3.10`, `mcp>=1.9.0`, `httpx>=0.28.1`
- Promoted to direct dependencies (already installed transitively via `mcp>=1.9.0`):
  - `starlette>=0.46.0` — lightweight async ASGI web framework & static file serving
  - `uvicorn>=0.34.0` — ASGI server for `bhookh serve`
  - `sse-starlette>=2.2.0` — standards-compliant Server-Sent Events responses

**Storage**:
- Server-side: In-memory `SessionStatusCache` only (no database). Reuses existing `~/.config/bhookh/tokens.json` via `AuthService`.
- Client-side: `localStorage` for recent searches (capped at 10) and last selected address selector. Service Worker caches **only** static app-shell assets (never `/api/*` responses).

**Testing**: `pytest` + `pytest-asyncio` using Starlette `TestClient` / `httpx.AsyncClient(ASGITransport(...))` with mocked `AuthService` and mocked LangGraph parser/fetchers. Fully offline and isolated from `.env` and `tokens.json`.

**Target Platform**: Desktop browsers (centered phone-width shell up to 430px) and iOS Safari / iPhone Home Screen standalone PWA (375px–430px edge-to-edge with safe-area insets).

**Project Type**: Single Python package (`src/bhookh/`) extended with a thin web/PWA presentation subpackage (`src/bhookh/web/`) and a new CLI command (`bhookh serve`).

**Performance Goals**:
- Initial skeleton cards and first SSE `parsing` event rendered within 500 ms of submitting a query (SC-002).
- End-to-end cached `GET /api/status` response under 20 ms after initial load; 0 redundant MCP calls across consecutive searches (SC-005).
- Static PWA shell payload under 50 KB uncompressed (excluding PNG icons).

**Constraints**:
- Strictly read-only: no order, checkout, payment, UPI, or address mutation controls anywhere.
- Exact `Decimal` monetary fidelity end-to-end (JSON strings + string-level `₹` formatting; zero JS float arithmetic).
- Zero OAuth tokens, refresh tokens, client secrets, or LLM API keys in responses, markup, logs, or client storage.
- Local-only default binding (`127.0.0.1:8000`) with no extra login gate in this milestone.
- Zero new unbundled packages or Node.js/npm build toolchain.

**Scale/Scope**: Single personal user, 1–2 concurrent browser tabs (desktop + iPhone), 4 API endpoints + static PWA shell.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Verification |
|---|---|---|
| **I. Simplicity First (KISS & YAGNI)** | PASS | Zero-build vanilla PWA; Starlette/Uvicorn/`sse-starlette` already in `.venv`; no database, no FastAPI, no Node toolchain, no in-app OAuth forms, no speculative reload/auth knobs. |
| **II. Explicit Over Implicit & Fail-Fast** | PASS | Strict Pydantic v2 validation on `CompareRequest` / `CompareProgressEvent` / `StatusResponse`; single explicit `bhookh serve --host --port` binding rule; specific exception handling with sanitized error events. |
| **III. Strict Read-Only Safety & Secret Hygiene** | PASS | Reuses existing LangGraph workflow and deny-first MCP policy untouched; no order/payment endpoints or buttons; `PlatformStatusSummary` strips all tokens/secrets; `Cache-Control: no-store` on `/api/*`; `Decimal` serialized as strings with zero JS float math. |
| **IV. Clean Layering & Modular Maintainability** | PASS | Core packages (`models`, `config`, `auth`, `mcp`, `agent`) remain completely UI-agnostic and gain zero web imports. `src/bhookh/web/` is a thin presentation/HTTP shell mirroring `src/bhookh/cli/`. `bhookh serve` stays a minimal Typer wrapper. |
| **V. Test-First (TDD) & Deterministic Testing** | PASS | Plan covers unit tests (`models`, `cache`, `streaming`) and contract tests (`http-api`, `serve_cli`, secret hygiene, PWA static assets) written Red–Green–Refactor, fully offline with injected fakes. |
| **VI. Static Code Quality & Documentation** | PASS | All new Python modules carry Python 3.12+ annotations, Google-style docstrings, and pass `ruff check`, `ruff format --check`, `ty check`, and `pydoclint src`. |
| **Dependency Discipline** | PASS | Promoted `starlette`, `uvicorn`, `sse-starlette` are already present in `uv.lock` as transitive dependencies of `mcp>=1.9.0`; no new external downloads introduced. Explicitly declared in `pyproject.toml` for stability. |

**Post-Design Re-Check**: PASS — Phase 1 artifacts (`data-model.md`, `contracts/http-api.md`, `quickstart.md`) uphold every principle with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/007-price-comparison-pwa/
├── spec.md                  # Feature specification
├── plan.md                  # This file
├── research.md              # Phase 0 technology & design decisions
├── data-model.md            # Phase 1 DTOs, reused domain models, localStorage schema
├── quickstart.md            # Phase 1 validation & launch guide
├── contracts/
│   └── http-api.md          # HTTP endpoints, SSE stream format, static PWA routes
└── tasks.md                 # Phase 2 output (/speckit-tasks — not created here)
```

### Source Code (repository root)

```text
src/bhookh/
├── cli/
│   ├── app.py               # Register `serve` command
│   └── serve_cmd.py         # `bhookh serve --host --port --model`
└── web/
    ├── __init__.py
    ├── app.py               # Starlette ASGI app factory (`create_web_app`) + routes
    ├── cache.py             # In-memory `SessionStatusCache` with `asyncio.Lock`
    ├── models.py            # Pydantic v2 DTOs (CompareRequest, CompareProgressEvent, StatusResponse)
    ├── streaming.py         # LangGraph `astream` -> SSE event generator & query composer
    └── static/
        ├── index.html       # Mobile-first Swiggy-inspired shell + iOS PWA meta tags
        ├── styles.css       # Warm light theme, cards, skeletons, bottom-sheet, safe areas
        ├── app.js           # ES module: search, chips, SSE client, cards, drawer, cache, history
        ├── manifest.webmanifest
        ├── sw.js            # Static app-shell caching only (network-only for /api/*)
        └── icons/
            ├── icon-192.png
            ├── icon-512.png
            └── apple-touch-icon.png

tests/
├── unit/
│   ├── test_web_models.py
│   ├── test_web_cache.py
│   └── test_web_streaming.py
└── contract/
    ├── test_web_api.py
    └── test_serve_cli.py
```

**Structure Decision**: Single-project `src/` layout matching existing `src/bhookh/` packages. `src/bhookh/web/` parallels `src/bhookh/cli/` as a second thin presentation adapter over the unchanged core packages (`models`, `config`, `auth`, `mcp`, `agent`).

## Dependency Justification

| Package | Version Constraint | Already in `uv.lock`? | Reason Needed |
|---|---|---|---|
| `starlette` | `>=0.46.0` | Yes (`1.10.0` via `mcp`) | Async ASGI routing, `JSONResponse`, `StaticFiles`, `TestClient` |
| `uvicorn` | `>=0.34.0` | Yes (`0.58.0` via `mcp`) | Local/private-network ASGI server invoked by `bhookh serve` |
| `sse-starlette` | `>=2.2.0` | Yes (`4.0.1` via `mcp`) | Reliable Server-Sent Events streaming for `POST /api/compare` |

## Complexity Tracking

No Constitution violations require justification.
