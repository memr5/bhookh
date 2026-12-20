# Phase 0 Research: Mobile-First Price Comparison Web App

**Feature**: `007-price-comparison-pwa`
**Date**: 2026-12-20

## Research Decisions

### 1. Backend HTTP & SSE Framework

- **Decision**: Use **Starlette** + **Uvicorn** + **sse-starlette**, promoted to direct runtime dependencies in `pyproject.toml`.
- **Rationale**:
  - `starlette` (`1.10.0`), `uvicorn` (`0.58.0`), and `sse-starlette` (`4.0.1`) are already installed in `.venv` as transitive dependencies of the official `mcp>=1.9.0` SDK.
  - Zero new packages are pulled into the lockfile or container footprint.
  - Only 4 JSON/SSE API endpoints plus static file serving are needed; Starlette provides native async ASGI support, `StaticFiles`, `JSONResponse`, `Request`, and `TestClient`/`ASGITransport` integration without FastAPI's extra dependency layer (Constitution Principle I: Simplicity First).
  - Explicitly listing them in `pyproject.toml` protects against future upstream `mcp` dependency changes.
- **Alternatives considered**:
  - *FastAPI*: Nice automatic OpenAPI generation, but adds an unnecessary new runtime dependency for a 4-endpoint single-user personal tool.
  - *stdlib `http.server`*: Poor async/SSE support and cannot cleanly invoke async LangGraph workflows.
  - *Separate Node/Express API*: Violates single-runtime Python architecture and duplicates Pydantic validation.

### 2. Frontend Architecture & PWA Toolchain

- **Decision**: Zero-build **vanilla HTML5 + CSS3 + ES Modules** served directly from `src/bhookh/web/static/`, with a Web App Manifest (`manifest.webmanifest`), minimal Service Worker (`sw.js`), and static PNG icons.
- **Rationale**:
  - Keeps the repository 100% `uv` / Python 3.12+ with zero Node.js, npm, Vite, or bundler setup.
  - Instant desktop iteration: edit a static file and refresh the browser (no build step).
  - The app is a single focused mobile-first comparison view with a bottom-sheet bill drawer and an address/status sheet—well within what clean modular ES JavaScript (~500 lines) handles without framework overhead.
  - Static shell stays tiny (<50 KB uncompressed) and loads immediately on mobile networks.
- **Alternatives considered**:
  - *React + Vite + Tailwind*: Strong DX for large multi-route SPAs, but introduces a second toolchain, build pipeline, and hundreds of MB of dependencies that are disproportionate for a personal single-screen PWA.
  - *HTMX / Jinja2 server-rendered templates*: Adds `jinja2` dependency and makes interactive bottom-sheet bill drawers, client-side `localStorage` recent searches, and custom SSE progress state machines less clean than a small ES module consuming typed JSON/SSE.

### 3. Real-Time Progress Streaming Protocol

- **Decision**: Use **Server-Sent Events (SSE)** over `POST /api/compare` (consumed in the browser via `fetch()` + `ReadableStream` with `AbortController`).
- **Rationale**:
  - One-way server-to-client progress updates (`parsing` → `checking_swiggy` / `checking_zomato` → `synthesizing` → `result` / `error`) match SSE semantics exactly; bidirectional WebSockets are unnecessary complexity.
  - Using `POST /api/compare` with a JSON body keeps natural-language queries, filter constraints, and prior clarification context out of URL query strings (avoiding URL length limits and accidental query logging).
  - `AbortController` makes cancelling stale in-flight streams trivial when a user submits a new query rapidly (edge case handling).
  - LangGraph already supports `graph.astream(..., stream_mode="updates")`, allowing `streaming.py` to emit real-time events directly from node execution boundaries without modifying core `agent/` modules.
- **Alternatives considered**:
  - *EventSource (`GET`)*: Cannot send structured JSON request bodies or easily handle custom HTTP error responses.
  - *WebSockets*: Unnecessary bidirectional complexity and reconnection machinery for a 5–20 second request/response stream.
  - *Long polling*: Adds unnecessary round trips and latency compared to native SSE streaming.

### 4. Connection Status & Saved Address Caching

- **Decision**: Use an **in-memory per-process `SessionStatusCache`** guarded by `asyncio.Lock` with lazy initial load on `GET /api/status` and explicit refresh on `POST /api/status/refresh`.
- **Rationale**:
  - Calling `AuthService.status(offline=False)` hits live Swiggy Food and Zomato MCP endpoints. Running it on every page load or search risks hitting upstream rate limits (SC-005).
  - Caching the latest `list[PlatformAuthReport]` snapshot and `last_refreshed_at` UTC timestamp in memory guarantees zero redundant platform calls across consecutive searches while keeping the design completely free of databases or extra files.
  - `asyncio.Lock` coalesces simultaneous initial requests (e.g., multiple tabs opening at once) into a single upstream fetch.
  - When a manual refresh encounters a platform rate limit or unreachable error, the per-platform report captures that detail without discarding useful prior status information or crashing the server.
- **Alternatives considered**:
  - *Persist status cache to disk*: Unnecessary stale-state risk across restarts and adds file-management complexity.
  - *Browser-only caching*: Doesn't protect upstream MCP endpoints across tab reloads or multiple devices (desktop + iPhone).

### 5. Exact INR Monetary Display (Zero Client-Side Float Math)

- **Decision**: Serialize all `Decimal` monetary fields as exact decimal strings via Pydantic v2 `model_dump(mode="json")`; format INR values on the frontend purely with string-level grouping and `₹` prefix.
- **Rationale**:
  - Upholds Constitution Principle III (`Decimal` everywhere, never `float`) and SC-003 (zero rounding discrepancies).
  - Formatting `"1234.50"` → `"₹1,234.50"` via string splitting avoids IEEE-754 floating-point conversions entirely.
- **Alternatives considered**:
  - *`Number(val)` + `Intl.NumberFormat`*: Converts exact decimal strings into JS binary floats, which risks rounding edge cases on large or fractional values.

### 6. Service Worker & Offline Behavior

- **Decision**: Network-only policy for `/api/*`; cache-first static shell caching for `/`, `/styles.css`, `/app.js`, `/manifest.webmanifest`, and `/icons/*` inside `sw.js`, paired with `Cache-Control: no-store` on all `/api/*` responses.
- **Rationale**:
  - Satisfies FR-017 and the offline edge case: installed iPhone Home Screen app launches cleanly even without connectivity and shows an explicit offline banner while **never** serving stale cached food prices as live data.
- **Alternatives considered**:
  - *Caching `/api/compare` responses*: Explicitly forbidden by FR-017 because live prices, surge fees, and coupons change constantly.

### 7. Desktop Preview & iPhone Home Screen Access

- **Decision**: Add `bhookh serve` Typer command defaulting to `--host 127.0.0.1 --port 8000`, with explicit flags for network binding (`--host 0.0.0.0` or private Tailscale IP) and optional `--model`.
- **Rationale**:
  - Default loopback binding keeps the unauthenticated single-user app private on the owner's machine (FR-001, FR-020).
  - Desktop browser renders a centered phone-width shell (`max-width: 430px`) on a warm light backdrop; iPhone renders edge-to-edge with `env(safe-area-inset-*)` spacing.
  - Full iPhone Safari Home Screen installability works when accessed over HTTPS (e.g., private-network TLS proxy / Tailscale Serve), documented in `quickstart.md`.
- **Alternatives considered**:
  - *Bundling self-signed TLS certs in `bhookh serve`*: Adds complexity and iOS trust-store friction; external private-network HTTPS (e.g., Tailscale Serve) is simpler and cleaner.
