# Phase 0 Research: Cross-Platform Food Price Comparator Agent (`bhookh` Phase 1)

**Feature Branch**: `001-price-comparator-agent` | **Date**: 2026-12-18

This document resolves all technical unknowns for `bhookh` Phase 1, covering the Swiggy Food and Zomato MCP authentication setup workflow (`bhookh auth` first) and the LangGraph cross-platform price comparator architecture.

---

## 1. Swiggy Food & Zomato MCP Endpoints and OAuth 2.1 Discovery

### Findings (Verified via Official Docs & Live RFC 8414/9728 Metadata)

| Property | Swiggy Food MCP | Zomato MCP |
| :--- | :--- | :--- |
| **MCP Endpoint (Streamable HTTP)** | `https://mcp.swiggy.com/food` | `https://mcp-server.zomato.com/mcp` |
| **Protected Resource Metadata (RFC 9728)** | `https://mcp.swiggy.com/.well-known/oauth-protected-resource` | `https://mcp-server.zomato.com/.well-known/oauth-protected-resource` |
| **Authorization Server Metadata (RFC 8414)** | `https://mcp.swiggy.com/.well-known/oauth-authorization-server` | `https://mcp-server.zomato.com/.well-known/oauth-authorization-server` |
| **Issuer** | `https://mcp.swiggy.com/auth` | `https://mcp-server.zomato.com/` |
| **Authorization Endpoint** | `https://mcp.swiggy.com/auth/authorize` | `https://mcp-server.zomato.com/authorize` |
| **Token Endpoint** | `https://mcp.swiggy.com/auth/token` | `https://mcp-server.zomato.com/token` |
| **Dynamic Client Registration (RFC 7591)** | `https://mcp.swiggy.com/auth/register` | `https://mcp-server.zomato.com/register` |
| **PKCE Method** | `S256` (OAuth 2.1) | `S256` (OAuth 2.1) |
| **Grant Types** | `authorization_code`, `refresh_token` | `authorization_code`, `refresh_token` |
| **Scopes Supported** | `mcp:tools`, `mcp:resources`, `mcp:prompts` | `mcp:tools`, `mcp:resources`, `mcp:prompts` |
| **Loopback Redirect Support** | Officially allows `http://localhost`, `http://localhost/callback`, `http://127.0.0.1`, `http://127.0.0.1/callback` | Strictly whitelists redirect URIs (`claude://claude.ai/settings/connectors`, `https://claude.ai/api/mcp/auth_callback`, `https://chatgpt.com/connector_platform_oauth_redirect`, `https://vscode.dev/redirect`, `https://insiders.vscode.dev/redirect`, `https://oauth.pstmn.io/v1/callback`); may reject `localhost` unless whitelisted |

### Decision: Official `mcp` Python SDK `OAuthClientProvider` with Simple Clickable-Link UX

- **Decision**: Implement `bhookh auth` on top of the official Python `mcp` SDK (`mcp.client.auth.OAuthClientProvider` + `mcp.client.streamable_http.streamable_http_client`), printing a clickable authorization URL in the terminal (and optionally launching the default browser) with a local loopback HTTP callback server (`http://127.0.0.1:<port>/callback`) for Swiggy (and Zomato if accepted), plus a clean fallback to a configurable whitelisted redirect URI with a paste-redirect-URL prompt if Zomato rejects loopback registration/authorization.
- **Rationale**:
  - Proven, standards-compliant RFC 8414/9728 discovery, RFC 7591 dynamic client registration, PKCE (`S256`), and automatic refresh-token rotation without hand-rolling OAuth cryptography.
  - Because `OAuthClientProvider` is an `httpx.Auth` implementation, the exact same auth provider attaches seamlessly to both standalone `bhookh auth` verification calls and LangChain/LangGraph MCP adapters.
  - Keeps user experience simple: one clickable link per platform, phone + OTP in the user's own browser (never collecting OTPs or passwords in the CLI), followed by a read-only verification check (`get_addresses` / address list tool).
- **Alternatives Considered**:
  - *Hand-rolled OAuth 2.1 client*: Rejected — duplicates battle-tested SDK discovery, PKCE, and refresh logic.
  - *`mcp-remote` Node/npx subprocess bridge*: Rejected — introduces a Node.js runtime dependency into a pure Python `uv` project and complicates per-platform status/error reporting.

---

## 2. Local Credential & Token Persistence

- **Decision**: Persist per-platform OAuth tokens (`OAuthToken`) and dynamic client registration metadata (`OAuthClientInformationFull`) in a local JSON file at `~/.config/bhookh/tokens.json` (respecting `BHOOKH_CONFIG_DIR` / `XDG_CONFIG_HOME`), enforcing `0700` directory permissions and `0600` file permissions with atomic temp-file writes (`os.replace`).
- **Rationale**:
  - Implements the `mcp.client.auth.TokenStorage` protocol directly.
  - Simple, portable, and reliable on headless Linux/WSL/macOS environments without OS keyring/DBus configuration issues.
  - Enables independent `bhookh auth status`, `bhookh auth refresh`, and `bhookh auth logout` commands.
- **Alternatives Considered**:
  - *OS keyring (`keyring`)*: Rejected for MVP due to frequent Linux headless/DBus backend failures.
  - *Environment variables only*: Rejected because OAuth 2.1 refresh tokens rotate and DCR client credentials are generated dynamically at login time.

---

## 3. CLI Framework & Phased Rollout Order

- **Decision**: Build a Python CLI (`bhookh`) using `typer` + `rich`, implementing the `bhookh auth` command group first (`login`, `status`, `refresh`, `logout`), followed by the Phase 1 comparison commands (`bhookh compare`, `bhookh chat`).
- **Rationale**:
  - `typer` provides typed CLI subcommands, clean help output, and effortless testing via `CliRunner`.
  - `rich` renders clickable OSC-8 terminal links for OAuth URLs, clean auth verification tables, and readable side-by-side landed-cost comparison tables.
  - Shipping `bhookh auth` first validates live Swiggy and Zomato MCP connectivity and tool schemas before wiring the LangGraph agent.
- **Alternatives Considered**:
  - *`argparse` only*: Rejected — verbose subcommand boilerplate and manual ANSI table/link formatting.
  - *Web UI / FastAPI first*: Rejected — user explicitly prioritized CLI starting with `bhookh auth`.

---

## 4. Agent Orchestration & LLM Provider

- **Decision**: Use **LangGraph + LangChain** (`langgraph`, `langchain`, `langchain-mcp-adapters`) with a structured **fan-out/fan-in graph** (parallel Swiggy and Zomato platform worker nodes feeding into a dedicated Matching & Comparison synthesizer node), backed by provider-agnostic `init_chat_model` (`BHOOKH_MODEL`, defaulting to Google Gemini via `langchain-google-genai`).
- **Rationale**:
  - **Latency (SC-003)**: Executing Swiggy and Zomato lookups concurrently cuts wall-clock time nearly in half compared to sequential single-agent tool calling, supporting the 15s (specific dish) and 25s (craving) targets.
  - **Fault Isolation (FR-011 / SC-006)**: Each platform node wraps its MCP session and auth/network error handling independently; if one platform fails, expires (`401`), or has no match, the graph still delivers the healthy platform's full landed-cost breakdown alongside a clear explanation.
  - **Model Flexibility**: `init_chat_model` allows switching between Gemini, OpenAI, or Anthropic via environment configuration without code changes.
- **Alternatives Considered**:
  - *Single ReAct agent with both servers' tools*: Rejected — tends to query platforms sequentially, increasing latency and making partial-failure guarantees harder to enforce deterministically.
  - *PydanticAI / custom loop*: Rejected — user selected LangGraph + LangChain.

---

## 5. Read-Only Boundary & Cart-Based Landed Cost Calculation

- **Decision**: Enforce the Phase 1 read-only boundary (FR-010, SC-005) deterministically at the MCP tool-loading adapter layer via an explicit **safety policy**:
  - **Allowed tools**: Discovery/read tools (addresses, restaurant search, menu search, restaurant menu, coupon listing, cart viewing) **plus** cart-composition tools (`flush_food_cart`, `update_food_cart`, `apply_food_coupon`, `get_food_cart`, and Zomato cart/coupon equivalents) required to obtain exact live packaging charges, delivery/surge fees, platform fees, GST, and applied coupon discounts (SC-002: within ±₹5).
  - **Hard-blocked tools** (never exposed to the LLM): All order placement, checkout submission, payment/UPI initiation, order cancellation, and address create/delete tools (e.g., `place_food_order`, `*checkout*`, `*pay*`, `*order*` write tools, `create_address`, `delete_address`).
  - **Cart state policy**: Leave the compared items in the user's cart after comparison so the user can directly open Swiggy or Zomato to check out manually (no warning needed for any prior cart items).
- **Rationale**:
  - Swiggy and Zomato MCP servers only compute exact GST, packaging, surge/distance fees, and coupon eligibility inside a live cart state.
  - Filtering forbidden tools out before binding tools to the LLM guarantees 0% order placement even under adversarial or explicit "order it now" user prompts (FR-010, SC-005).
- **Alternatives Considered**:
  - *Prompt-only read-only instruction*: Rejected — fails deterministic safety guarantee (SC-005).
  - *Flushing cart after comparison*: Rejected per user preference — keeping the cart populated makes manual checkout effortless.
  - *Forbidding cart tools entirely*: Rejected — cannot reliably meet SC-002 (±₹5 accuracy on fees, GST, and coupons).

---

## 6. Cross-Platform Restaurant & Menu Item Matching

- **Decision**: Perform structured LLM-assisted semantic matching in the synthesizer node using Pydantic structured output (`with_structured_output`), augmented by normalized string/locality pre-signals (name normalization, branch/locality comparison, veg/non-veg tag check, portion/variant extraction).
- **Rationale**:
  - Handles real-world Swiggy vs. Zomato naming discrepancies (e.g., `"Meghana Foods - Koramangala"` vs `"Meghana Foods (Koramangala 5th Block)"`, `"Half"` vs `"500ml"` vs `"Serves 1"`).
  - Explicitly models `variant_mismatch` and `missing_items` fields in the Pydantic output schema so incompatible portion sizes or multi-item stockouts are surfaced rather than silently compared (FR-005, FR-009, SC-004).
- **Alternatives Considered**:
  - *Pure Levenshtein/fuzzy string matching*: Rejected — brittle on branch suffixes, combo naming, and Indian dish portion conventions.

---

## 7. Saved Address Retrieval, `structuredContent` Parsing & Pagination (Live Swiggy & Zomato Schemas)

### Live Tool Inspection Findings (Bug Root Cause Analysis)

During live testing against the authenticated Swiggy Food and Zomato MCP servers, `bhookh auth status` / `bhookh auth login` reported only `1` saved address on Swiggy despite the account having 5 saved addresses. Inspecting the live `CallToolResult` payloads revealed three compounding defects:

1. **`CallToolResult.structuredContent` was ignored (primary cause)**:
   - Both official MCP servers return machine-readable data in MCP's `CallToolResult.structuredContent` field, while `CallToolResult.content[0].text` on Swiggy is a **human-readable plain-text summary** (not JSON), e.g.:
     ```text
     Found 5 saved addresses (page 1 of 1, showing 5):
     1. [Friends and Family] ... (ID: ...)
     2. [Friends and Family] ... (ID: ...)
     ```
   - `auth/service.py::_extract_addresses_from_tool_result` only read `content[0].text`, attempted `json.loads()`, caught `json.JSONDecodeError`, and fell back to `return (1 if combined.strip() else 0), []` — hardcoding the count to `1` with zero labels.
   - `agent/nodes.py::_parse_locations_from_tool_result` also ignored `structuredContent` and returned `[]` on `JSONDecodeError`, which breaks `bhookh compare` on Swiggy with `"No saved delivery addresses found"`.
2. **Platform-specific envelope and field names were unmapped**:
   - **Swiggy (`get_addresses`) `structuredContent`**:
     ```json
     {
       "addresses": [
         {
           "id": "<str>",
           "addressLine": "<str>",
           "phoneNumber": "<str>",
           "addressCategory": "<str>",
           "addressTag": "<str>"
         }
       ],
       "total": 5,
       "pagination": {
         "page": 1,
         "pageSize": 10,
         "total": 5,
         "totalPages": 1,
         "hasMore": false
       },
       "resolution": {
         "resolutionSource": "<str>",
         "needsUserClarification": true,
         "candidateAddressIds": ["<str>"],
         "defaultAddressId": "<str>",
         "scoreUsed": 1
       }
     }
     ```
     - Swiggy uses `addressTag` / `addressCategory` for labels, `addressLine` for the formatted address, and `resolution.defaultAddressId` for the default/preselected address ID.
   - **Zomato (`get_saved_addresses_for_user`) `structuredContent`**:
     ```json
     {
       "result": {
         "addresses": [
           {
             "address_id": "<str>",
             "location_name": "<str>",
             "label": "<str>"
           }
         ],
         "success": true,
         "message": null
       }
     }
     ```
     - Zomato nests `addresses` inside `"result"` (singular) and stores the formatted address in `"location_name"`.
3. **Swiggy pagination (`page` / `pageSize` / `hasMore`) was unhandled**:
   - Swiggy's `get_addresses` returns at most 10 addresses per page (`default: 10, max: 10`). Accounts with >10 saved addresses require fetching subsequent pages (`page=2, 3, ...`) while `pagination.hasMore` is `true` so both `bhookh auth` reporting and `bhookh compare --address <label>` see every saved address.

### Decision: Shared `src/bhookh/mcp/addresses.py` Module with `structuredContent`-First Parsing & Pagination

- **Decision**: Consolidate all saved-address fetching and parsing into a single module `src/bhookh/mcp/addresses.py`, called by both `src/bhookh/auth/service.py` and `src/bhookh/agent/nodes.py`:
  1. **Payload extraction precedence**: Read `CallToolResult.structuredContent` first (when `dict` or `list`); if absent, attempt `json.loads()` on concatenated `TextContent` blocks; only if neither yields structured data, fall back to parsing numbered plain-text address lines (never hardcoding `1` for multi-line plain text).
  2. **Envelope & field normalization**: Unwrap top-level lists or dict containers (`addresses`, `saved_addresses`, `items`, `data`, `result`, `results`, including one level of nesting such as `result.addresses` and `data.addresses`). Map Swiggy fields (`id`, `addressTag` / `addressCategory`, `addressLine`, `resolution.defaultAddressId`) and Zomato fields (`address_id`, `label`, `location_name`) into canonical `DeliveryLocation` models.
  3. **Pagination**: Inspect the tool's `inputSchema` (for `page` support) and response `pagination` object (`hasMore`, `page`, `totalPages`). When `hasMore` is `True`, request subsequent pages (`page=2..MAX_ADDRESS_PAGES`, defensive cap `20`), deduplicating by `address_id` while preserving server rank order.
- **Rationale**:
  - Eliminates duplicated parsing logic between Milestone 1 (`auth/service.py`) and Milestone 2 (`agent/nodes.py`), ensuring auth verification and comparison lookups agree 100% on saved address counts, labels, and IDs.
  - Handles both current Swiggy/Zomato `structuredContent` schemas and older/mocked JSON-in-`TextContent` responses seamlessly.
- **Alternatives Considered**:
  - *Patching `auth/service.py` regex-parsing `content[0].text` only*: Rejected — leaves `agent/nodes.py` broken on Swiggy, loses `address_id` / `defaultAddressId` / `pagination` metadata, and is brittle against text-formatting changes.
  - *Platform-specific hard-coded parsers with no fallback*: Rejected — breaks existing unit/contract tests that mock JSON `TextContent` and is less resilient to minor upstream field renames.

---

## 8. Address Disambiguation via Building / Society Name Extraction

### Problem Analysis (Observed on Both Swiggy & Zomato)

Live account testing revealed that saved address labels are frequently ambiguous on **both** platforms:
- **Swiggy (`get_addresses`)**: Multiple saved addresses routinely share the same generic `addressCategory` / `addressTag` (e.g., multiple `"Friends and Family"`, `"Other"`, or `"Home"` entries), while the actual distinguishing building, apartment, or society name lives inside the comma-separated `addressLine` string.
- **Zomato (`get_saved_addresses_for_user`)**: Multiple saved addresses similarly share generic `label` values (`"Home"`, `"Work"`, `"Other"`, `"Hotel"`) or omit custom labels, with the building/society/complex name embedded inside `location_name`.
- **Downstream impacts**:
  1. `bhookh auth status` / `bhookh auth login` printed only raw labels (e.g., `5 saved (Friends and Family, Friends and Family, Home, Other, Work)`), making it impossible to tell which address is which.
  2. `select_delivery_location()` silently picked the **first** address matching a label (`--address "Friends and Family"`), risking pricing from the wrong location without warning.
  3. `ComparatorState` merged `resolved_address_label` into a single string (`existing or incoming`), hiding which specific building/society each platform resolved to.
  4. Users had no quick read-only command (`bhookh addresses` or `/address` in `bhookh chat`) to inspect saved addresses with their building/society names before comparing.

### Decision: Deterministic Building/Society Extraction, Disambiguated Display Names, and Ambiguity Detection

- **Decision**:
  1. **Deterministic building/society extractor (`extract_building_or_society` in `src/bhookh/mcp/addresses.py`)**: Parse `formatted_address` (`addressLine` on Swiggy, `location_name` on Zomato) into comma-separated segments, skip leading flat/house/floor/door unit prefixes (e.g., `Flat 404`, `B-1203`, `3rd Floor`, `#12`) and trailing PIN codes/state/country tokens, prioritize segments containing Indian residential/commercial building keywords (`Apartments`, `Residency`, `Enclave`, `Heights`, `Towers`, `Society`, `CHS`, `Park`, `Plaza`, `Gardens`, `Complex`, `Tech Park`, `Campus`, etc.) or the first descriptive non-unit segment, and cap length cleanly for terminal tables.
  2. **Canonical `display_name` on `DeliveryLocation`**: Combine `label` and `building_or_society` as `"<label> — <building_or_society>"` (falling back to `label` when no distinct building/society name is extracted or when it duplicates `label`).
  3. **Disambiguated visibility everywhere**:
     - `bhookh auth status` and `bhookh auth login` display `display_name` entries (e.g., `Home — Prestige Shantiniketan`, `Friends and Family — Lodha Belmondo`) and include structured `addresses` in `--json` output.
     - Add a read-only `bhookh addresses` command (and enhance `/address` with no args in `bhookh chat`) listing all saved addresses across both apps with `Platform | Label | Building / Society | Full Address | Default | ID`.
     - Track per-platform resolved addresses (`resolved_addresses: dict[Platform, str]`) in `ComparatorState` and `ComparisonResult` so the user sees the exact `Label — Building/Society` used by both Swiggy and Zomato.
  4. **Unambiguous selection & clarification (`resolve_delivery_location`)**: Match user hints (`--address`, `/address`, or natural-language `address_hint`) against `address_id` → `display_name` / `building_or_society` → `label` → `formatted_address`. When a hint matches **2 or more** distinct addresses (e.g., `--address "Friends and Family"` with two different societies), return an explicit ambiguity result listing the candidate `display_name`s so `bhookh` asks the user to clarify (FR-003, FR-012) instead of silently picking the first one.
- **Rationale**:
  - Zero extra LLM latency or token cost: building/society extraction is 100% deterministic, fast, and unit-testable across Indian address formats on both Swiggy and Zomato.
  - Allows users to target an address naturally by building/society name (e.g., `--address "Prestige Shantiniketan"` or `"Compare biryani delivered to Lodha Belmondo"`), which works identically across Swiggy and Zomato even when the two apps have different labels (`"Home"` vs `"Other"`) for the exact same apartment!
  - Preserves strict backward compatibility with existing `DeliveryLocation` fields and `bhookh auth status --json` schema.
- **Alternatives Considered**:
  - *LLM-based address parsing on every `bhookh auth status` call*: Rejected — adds latency, requires an LLM API key during `bhookh auth` (Milestone 1 must work without `GOOGLE_API_KEY`), and introduces non-determinism.
  - *Showing full raw `addressLine` / `location_name` inline in `bhookh auth status`*: Rejected — Indian addresses are often 100–200 characters long and blow out Rich table columns; showing a concise `Label — Building/Society` in status tables and full addresses in `bhookh addresses` keeps both views scannable.
  - *Exposing only numeric indices (`--address 2`)*: Rejected — indices differ between Swiggy and Zomato and shift when users add/reorder addresses; building/society names are human-memorable and work across both apps simultaneously.

---

## 9. Swiggy MCP Tool JSON Schema Compatibility with Google GenAI & `ExceptionGroup` Unwrapping

### Problem Analysis (Observed via `bhookh compare "I want to eat a BMT from Subway"`)

Live execution of `uv run bhookh compare "I want to eat a BMT from Subway"` failed to fetch any quotes from Swiggy Food while Zomato succeeded. Direct inspection of the live Swiggy Food MCP server (`https://mcp.swiggy.com/food`) tool schemas and `langchain_google_genai._function_utils.convert_to_genai_function_declarations` identified three compounding root causes:

1. **Non-string `enum` in Swiggy's `search_menu` JSON Schema (Fatal Crash)**:
   - Swiggy's `search_menu` tool defines:
     ```json
     "vegFilter": {
       "type": "number",
       "description": "Veg filter flag (0 or 1)...",
       "enum": [0, 1]
     }
     ```
   - Google GenAI's `google.genai.types.Schema` (OpenAPI 3.0 subset) restricts `enum` strictly to `list[str]`. When `langchain-google-genai` converts Swiggy's filtered tools for `ChatGoogleGenerativeAI`, Pydantic raises:
     `ValidationError: 2 validation errors for Schema — enum.0: Input should be a valid string (input_value=0, input_type=int); enum.1: Input should be a valid string (input_value=1, input_type=int)`.
   - Because `create_agent()` binds all 10 filtered Swiggy tools upfront before the first LLM call, this single schema error aborts the entire `swiggy_node` before any Swiggy search or menu tool can execute.
2. **Unsupported required-only `anyOf` clauses in Swiggy tool schemas**:
   - Swiggy's `search_restaurants`, `search_menu`, and `update_food_cart` emit top-level `"anyOf": [{"required": ["addressId"]}, {"required": ["latitude", "longitude"]}]`, which `google.genai.types.Schema` does not support (emitting noisy warnings on every invocation and risking rejections on strict schema validators).
3. **Opaque `ExceptionGroup` wrapping hides root causes in `_classify_platform_exception`**:
   - `open_platform_mcp_session()` wraps `streamable_http_client` and `ClientSession`, both of which use `anyio.create_task_group()`. Any exception raised inside `_run_live_platform_worker()` (including `ValidationError`, `AuthRequiredError`, or `httpx.HTTPStatusError` 401) propagates out wrapped in nested `BaseExceptionGroup("unhandled errors in a TaskGroup (1 sub-exception)", [...])`.
   - `_classify_platform_exception()` only checked `isinstance(exc, ...)` and `str(exc)` on the outer `ExceptionGroup`, failing to detect `AuthRequiredError`/401 inside the group and displaying `"Swiggy lookup failed: unhandled errors in a TaskGroup (1 sub-exception)"` instead of the real error.

### Decision: Deterministic MCP Tool JSON Schema Sanitization + `ExceptionGroup` Unwrapping

- **Decision**:
  1. **Schema sanitization in `src/bhookh/mcp/client.py`**: Add `sanitize_tool_json_schema(schema: dict[str, Any]) -> dict[str, Any]` and apply it inside `load_filtered_platform_tools()` (via `tool.model_copy(update={"args_schema": ...})` for dict `args_schema`s) after `filter_allowed_tools()`:
     - **Non-string `enum` normalization**: Recursively inspect every schema node. When `"enum"` is present and contains any non-string value (e.g., `int`, `float`, `bool`), remove `"enum"`, preserve the original `"type"` (e.g., `"number"` / `"integer"`) so the LLM still emits native JSON numbers expected by Swiggy's MCP server validator, append `(Allowed values: <csv>)` to `"description"` when not already mentioned, and set `"minimum"` / `"maximum"` when all enum entries are numeric (excluding `bool`).
     - **Required-only `anyOf` / `oneOf` stripping**: Remove `"anyOf"` or `"oneOf"` arrays whose branches contain only `"required"` constraints (e.g., `[{"required": ["addressId"]}, {"required": ["latitude", "longitude"]}]`), keeping all properties and descriptions intact.
  2. **Recursive `BaseExceptionGroup` unwrapping in `src/bhookh/agent/nodes.py`**: Add `_unwrap_exception_leaves(exc: BaseException) -> list[BaseException]` and use it in `_classify_platform_exception()` so `AuthRequiredError`, HTTP `401`, and general errors inside `anyio` TaskGroups are accurately classified and their real root-cause message is surfaced in `PlatformQuote.status_reason`.
  3. **Direct `addressId` guidance in `_PLATFORM_WORKER_SYSTEM_PROMPT`**: Explicitly instruct the worker to pass the pre-resolved `selected_address.address_id` as `addressId` (Swiggy) / `address_id` (Zomato) on search/menu/cart tool calls rather than redundantly calling `get_addresses`.
- **Rationale**:
  - Fixes Swiggy Food tool binding deterministically for Gemini (`langchain-google-genai`) while remaining 100% compatible with OpenAI, Anthropic, and Swiggy's server-side JSON Schema validator.
  - Protects against future upstream Swiggy or Zomato MCP schema additions that use numeric/boolean `enum`s or required-only `anyOf` blocks.
  - Eliminates opaque `"unhandled errors in a TaskGroup"` failures so auth expirations and platform errors are always actionable.
- **Alternatives Considered**:
  - *Converting numeric `enum: [0, 1]` to string `enum: ["0", "1"]` with `type: "string"`*: Rejected — causes the LLM to pass `"1"` (string) to Swiggy MCP, which fails Swiggy's server-side validation expecting `"type": "number"`.
  - *Blocking or dropping `search_menu` from Swiggy's allowed tools*: Rejected — `search_menu` is a primary dish-search tool on Swiggy Food and is needed for accurate dish lookup and craving discovery.
  - *Forking or monkey-patching `langchain-google-genai`*: Rejected — fragile across package upgrades; sanitizing MCP tool JSON schemas at our own MCP client boundary (`src/bhookh/mcp/client.py`) is clean, provider-agnostic, and directly unit-testable.
