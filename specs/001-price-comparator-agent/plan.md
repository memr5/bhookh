# Implementation Plan: Cross-Platform Food Price Comparator Agent (`bhookh` Phase 1)

**Branch**: `001-price-comparator-agent` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

**Note**: This plan was generated via `/grill-me /speckit-plan` using the official Swiggy Food and Zomato MCP documentation and live OAuth 2.1 discovery metadata. Implementation is sequenced into **Milestone 1 (`bhookh auth` setup workflow)** followed by **Milestone 2 (LangGraph Cross-Platform Price Comparator CLI)**.

## Summary

Build `bhookh` Phase 1 as a Python 3.12+ CLI (`typer` + `rich`) that compares true landed food-delivery costs (item subtotal, packaging, delivery/surge fees, platform fee, taxes/GST, best eligible coupon, and ETA/rating metadata) across Swiggy Food (`https://mcp.swiggy.com/food`) and Zomato (`https://mcp-server.zomato.com/mcp`) via their official Streamable HTTP MCP servers.

- **Milestone 1 (`bhookh auth` first)**: A standalone, proven OAuth 2.1 + PKCE (`S256`) + RFC 7591 Dynamic Client Registration authentication workflow built on the official Python `mcp` SDK (`OAuthClientProvider`), presenting clickable terminal authorization links, persisting tokens in `~/.config/bhookh/tokens.json` (`0600`), handling Zomato's whitelisted redirect URI constraint cleanly via configurable redirect/manual callback fallback, and verifying live connectivity via a shared read-only address fetcher (`src/bhookh/mcp/addresses.py`) that parses MCP `CallToolResult.structuredContent` (with JSON/plain-text fallbacks), follows Swiggy `get_addresses` pagination (`pagination.hasMore`), and deterministically extracts building/society names from `addressLine` / `location_name` so saved addresses are clearly disambiguated across both apps (`bhookh auth status` and `bhookh addresses`).
- **Milestone 2 (Price Comparator Agent)**: A LangGraph fan-out/fan-in workflow (`langgraph`, `langchain`, `langchain-mcp-adapters`, provider-agnostic `init_chat_model` defaulting to Google Gemini) with parallel Swiggy and Zomato worker nodes and a dedicated cross-platform Matching & Comparison synthesizer node. Supports unambiguous delivery address selection by label, building/society name, or address ID (prompting for clarification with `Label — Building/Society` choices when a generic label like `"Friends and Family"` or `"Other"` matches multiple addresses, and surfacing per-platform resolved addresses in the comparison header). Order placement, checkout, payment, and address-mutation tools are hard-blocked at the MCP adapter layer; cart tools are allowed for exact landed-cost calculation and compared items are left in the user's cart for manual checkout. Filtered MCP tool JSON schemas are sanitized in `src/bhookh/mcp/client.py` (normalizing non-string `enum`s such as Swiggy `search_menu.vegFilter` `[0, 1]` while preserving numeric types, and stripping required-only `anyOf`/`oneOf` clauses) so Google GenAI tool binding succeeds reliably across all Swiggy and Zomato tools, and `src/bhookh/agent/nodes.py` unwraps nested `anyio` `BaseExceptionGroup`s so platform errors and 401/auth failures surface actionable root causes.

## Technical Context

**Language/Version**: Python 3.12+ (managed with `uv`, existing `pyproject.toml` + `uv.lock`)

**Primary Dependencies**:
- Milestone 1 (Auth & CLI): `mcp` (official Python SDK with `OAuthClientProvider` + `streamable_http_client`), `httpx`, `pydantic>=2`, `typer`, `rich`
- Milestone 2 (Agent): `langgraph`, `langchain`, `langchain-mcp-adapters`, `langchain-google-genai` (default provider via `init_chat_model`; configurable via `BHOOKH_MODEL`)

**Storage**: Local JSON token store at `~/.config/bhookh/tokens.json` (`0600` file permissions, `0700` parent directory, overridable via `BHOOKH_CONFIG_DIR` / `XDG_CONFIG_HOME`); no database required for Phase 1.

**Testing**: `pytest`, `pytest-asyncio` (`asyncio_mode = "auto"`), `ruff`, `ty`, `pydoclint` (already configured in `pyproject.toml` and `.pre-commit-config.yaml`).

**Target Platform**: Linux / macOS local developer CLI (Python 3.12+).

**Project Type**: Single Python CLI application (`src/bhookh/`).

**Performance Goals**: Single-restaurant comparisons within 15s (p90) and open-ended craving discovery within 25s (p90) via parallel Swiggy/Zomato LangGraph fan-out (SC-003); landed-cost accuracy within ±₹5 of live checkout total (SC-002).

**Constraints**:
- Strict Phase 1 read-only safety: 0 orders placed, 0 payment/checkout flows initiated (FR-010, SC-005), enforced deterministically by MCP tool allowlist/blocklist.
- Never prompt for or store user passwords/OTPs; browser OAuth 2.1 + PKCE only.
- Graceful degradation when one platform is unauthenticated, closed, out-of-stock, or unreachable (FR-011, SC-006).
- Must account for Zomato's whitelisted OAuth redirect URI restriction while keeping Swiggy's native loopback OAuth seamless.

**Scale/Scope**: Single-user personal CLI assistant; 2 official remote MCP servers (Swiggy Food, Zomato); 4 prioritized user stories in `spec.md`.

## Constitution Check

*GATE: Evaluated before Phase 0 and re-checked post-Phase 1 design.*

- `.specify/memory/constitution.md` has not been created yet (only `.constitution-template.json` exists). No project constitution violations exist.
- Verified alignment with repository quality gates in `pyproject.toml`:
  - `src/` layout matching `[tool.ty.src] include = ["src", "tests"]`.
  - Google-style docstrings (`ruff` rule `D` + `pydoclint`), `pathlib` usage (`PTH`), security checks (`S` / flake8-bandit), and strict typing (`ty`).
  - Async-first design matching `pytest-asyncio` (`asyncio_mode = "auto"`).
  - Post-Phase 1 design check: **PASS** — clean separation between `auth/` (Milestone 1) and `agent/` (Milestone 2), zero unjustified abstractions.

## Project Structure

### Documentation (this feature)

```text
specs/001-price-comparator-agent/
├── plan.md                        # This file (/speckit-plan output)
├── research.md                    # Phase 0 research (Swiggy & Zomato MCP OAuth + LangGraph)
├── data-model.md                  # Phase 1 Pydantic domain & LangGraph state models
├── quickstart.md                  # Phase 1 end-to-end validation guide
├── contracts/
│   ├── cli-contract.md            # CLI commands, flags, exit codes, env vars
│   └── mcp-safety-contract.md     # MCP endpoints, token storage security, tool blocklist
└── tasks.md                       # Phase 2 output (/speckit-tasks - not created here)
```

### Source Code (repository root)

```text
src/
└── bhookh/
    ├── __init__.py
    ├── config.py                  # Settings & env var resolution (BHOOKH_CONFIG_DIR, BHOOKH_MODEL, MCP URLs)
    ├── auth/                      # Milestone 1: Swiggy & Zomato OAuth 2.1 + PKCE setup workflow
    │   ├── __init__.py
    │   ├── models.py              # Platform, PlatformEndpointConfig, StoredPlatformAuth, PlatformAuthReport
    │   ├── storage.py             # FileTokenStorage (mcp TokenStorage impl, 0600 atomic JSON)
    │   ├── callback.py            # Local loopback HTTP callback server + manual redirect URL paste fallback
    │   ├── provider.py            # OAuthClientProvider factory + clickable URL display handler
    │   └── service.py             # login, status, refresh, logout + read-only MCP address verification
    ├── mcp/                       # Milestone 2: Filtered Streamable HTTP MCP client layer
    │   ├── __init__.py
    │   ├── policy.py              # Hard-blocked order/payment/address-mutation tool filter (FR-010)
    │   ├── addresses.py           # Shared structuredContent-first, paginated saved-address fetcher, building/society extractor & disambiguator (Swiggy & Zomato)
    │   └── client.py              # Per-platform MCP session, safety-filtered LangChain tool loader & OpenAPI/Gemini JSON Schema sanitizer
    ├── models/                    # Milestone 2: Comparison domain models
    │   ├── __init__.py
    │   └── comparison.py          # FoodQuery, LandedCostBreakdown, PlatformQuote, ComparisonResult
    ├── agent/                     # Milestone 2: LangGraph fan-out/fan-in comparator workflow
    │   ├── __init__.py
    │   ├── state.py               # ComparatorState schema
    │   ├── nodes.py               # parse_query_node, swiggy_node, zomato_node, synthesize_node (with BaseExceptionGroup unwrapping)
    │   └── graph.py               # Compiled LangGraph StateGraph (parallel platform fan-out/fan-in)
    └── cli/                       # Typer + Rich CLI entrypoints
        ├── __init__.py
        ├── app.py                 # Root `bhookh` Typer app (`auth`, `addresses`, `compare`, `chat`)
        ├── auth_cmd.py            # `bhookh auth login|status|refresh|logout` & `bhookh addresses`
        ├── compare_cmd.py         # `bhookh compare` & `bhookh chat` (including `/address` listing & building/society selection)
        └── render.py              # Rich tables for auth status, saved addresses, clickable links, and side-by-side comparisons

tests/
├── unit/
│   ├── test_token_storage.py      # 0600 permissions, atomic writes, round-trip serialization
│   ├── test_callback_server.py    # Loopback code/state capture & manual URL parsing
│   ├── test_mcp_policy.py         # Deterministic blocking of order/payment/address-mutation tools
│   ├── test_mcp_client.py         # MCP JSON Schema sanitization (non-string enums, required-only anyOf) & Gemini tool conversion
│   ├── test_mcp_addresses.py      # structuredContent parsing, Swiggy pagination, Zomato result envelope, building/society extraction & ambiguity detection
│   └── test_comparison_models.py  # LandedCostBreakdown validation, variant mismatch & savings math
├── contract/
│   ├── test_auth_cli.py           # `bhookh auth` CLI exit codes, clickable link output, status/logout
│   └── test_compare_cli.py        # `bhookh compare` JSON/table contract, read-only refusal, partial availability
└── integration/
    └── test_comparator_graph.py   # Fan-out/fan-in graph with mocked Swiggy & Zomato MCP tool responses
```

**Structure Decision**: Single-package `src/bhookh/` layout aligned with `pyproject.toml` (`ty` includes `src` and `tests`). Isolating `src/bhookh/auth/` from `src/bhookh/agent/` allows Milestone 1 (`bhookh auth`) to be implemented, tested, and verified end-to-end against live Swiggy and Zomato MCP servers before adding any LLM/LangGraph logic.

## Complexity Tracking

No constitution violations. Architecture stays minimal: one Python package, one local JSON token store (`0600`), one LangGraph fan-out/fan-in workflow.
