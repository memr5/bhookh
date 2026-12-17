# MCP Client & Read-Only Safety Contract

**Feature Branch**: `001-price-comparator-agent` | **Date**: 2026-12-18

This contract defines how `bhookh` connects to the official Swiggy Food and Zomato remote MCP servers, enforces the Phase 1 read-only safety boundary (FR-010, SC-005), and isolates per-platform failures (FR-011, SC-006).

---

## 1. Remote MCP Server Endpoints

| Platform | Transport | Endpoint | Auth Mechanism |
| :--- | :--- | :--- | :--- |
| `swiggy` | Streamable HTTP | `https://mcp.swiggy.com/food` | OAuth 2.1 + PKCE (`S256`) + RFC 7591 DCR |
| `zomato` | Streamable HTTP | `https://mcp-server.zomato.com/mcp` | OAuth 2.1 + PKCE (`S256`) + RFC 7591 DCR |

---

## 2. `FileTokenStorage` Contract (`src/bhookh/auth/storage.py`)

Implements `mcp.client.auth.TokenStorage` scoped to a single `Platform` while sharing `~/.config/bhookh/tokens.json`:
- `async def get_tokens() -> OAuthToken | None`
- `async def set_tokens(tokens: OAuthToken) -> None`
- `async def get_client_info() -> OAuthClientInformationFull | None`
- `async def set_client_info(client_info: OAuthClientInformationFull) -> None`
- **Security invariants**:
  - Parent directory created with mode `0o700`.
  - File written via temporary sibling file + `os.chmod(tmp, 0o600)` + atomic `os.replace`.
  - Tokens are NEVER logged or printed to stdout/stderr.

---

## 3. Tool Safety Policy (`src/bhookh/mcp/policy.py`)

Every MCP tool discovered from Swiggy or Zomato MUST pass `is_tool_allowed(platform: Platform, tool_name: str) -> bool` before being converted to a LangChain tool or exposed to any LLM node.

### Hard-Blocked Patterns (Deny-First)
Any tool whose lowercased name matches any of the following is **unconditionally blocked**:
- Order placement / checkout / payment: `place_food_order`, `*place_order*`, `*checkout*`, `*pay*`, `*payment*`, `*upi*`, `*confirm_order*`, `*cancel_order*`
- Address mutation: `create_address`, `delete_address`, `*add_address*`, `*remove_address*`, `*update_address*`
- Account / profile mutation: `*logout*`, `*delete_account*`

### Allowed Tool Categories
1. **Read-Only Discovery**: `get_addresses`, `search_restaurants`, `search_menu`, `get_restaurant_menu`, `fetch_food_coupons`, `get_food_cart`, and Zomato equivalents (`*address*` read, `*search*`, `*restaurant*`, `*menu*`, `*offer*`, `*coupon*`, `*cart*` read).
2. **Cart Composition for Landed-Cost Calculation**: `flush_food_cart`, `update_food_cart`, `apply_food_coupon`, and Zomato cart/coupon-application equivalents. Compared items are intentionally left in the user's cart after comparison so the user can check out manually in the respective app.

### Verification Invariant
- Unit tests MUST verify that `place_food_order` and all payment/checkout/address-mutation tool names are stripped from the tool list passed to LangGraph nodes.
- If the user's query has `QueryIntent.ORDER_ATTEMPT`, the graph short-circuits before invoking any platform tool and returns `ComparisonResult.read_only_refusal`.

---

## 4. Fault Isolation & Partial Availability Contract

Each platform worker (`swiggy_node`, `zomato_node`) MUST catch and classify platform errors into `PlatformQuote(status=..., status_reason=...)` rather than raising unhandled exceptions that abort the sibling platform:
- **TaskGroup / `ExceptionGroup` Unwrapping**: Because `open_platform_mcp_session` nests `anyio` TaskGroups (`streamable_http_client` + `ClientSession`), `_classify_platform_exception` MUST recursively unwrap `BaseExceptionGroup` / `ExceptionGroup` leaf exceptions before classifying the error or formatting `status_reason` (never surfacing opaque `"unhandled errors in a TaskGroup"` strings).
- `401 Unauthorized` / expired refresh token → `PlatformQuoteStatus.AUTH_REQUIRED` with hint: `"Run 'bhookh auth login <platform>' to reconnect."`
- Network timeout / HTTP 5xx / MCP transport error → `PlatformQuoteStatus.PLATFORM_ERROR`
- Restaurant not found / closed / out of stock → `NOT_LISTED` / `CLOSED` / `OUT_OF_STOCK`

---

## 5. Saved Address Retrieval & Parsing Contract (`src/bhookh/mcp/addresses.py`)

Both `bhookh auth` verification (`src/bhookh/auth/service.py`) and LangGraph platform workers (`src/bhookh/agent/nodes.py`) MUST retrieve saved addresses through the shared `fetch_saved_addresses(platform, session)` helper:

1. **Tool Selection**: Discover tools via `session.list_tools()`, filter through `is_tool_allowed(platform, tool.name)`, and select the read-only address listing tool (`get_addresses` on Swiggy, `get_saved_addresses_for_user` on Zomato, or any allowed tool containing `"address"` and `"get"`/`"list"`).
2. **Payload Extraction Precedence**:
   - **Priority 1**: `CallToolResult.structuredContent` (when a `dict` or `list`).
   - **Priority 2**: JSON parsed from concatenated `TextContent` blocks in `CallToolResult.content`.
   - **Priority 3**: Numbered plain-text line fallback (e.g., `1. [Category] ... (ID: ...)`) when neither `structuredContent` nor JSON text is present — MUST NOT hardcode count = `1` for multi-line plain-text responses.
3. **Envelope & Field Mapping**:
   - Unwrap address arrays from top-level lists or dict keys `addresses`, `saved_addresses`, `items`, `data`, `result`, `results` (including 1-level nesting such as Zomato's `result.addresses` or `data.addresses`).
   - Map Swiggy fields (`id`, `addressTag` / `addressCategory`, `addressLine`, `resolution.defaultAddressId`) and Zomato fields (`address_id`, `label`, `location_name`) into `DeliveryLocation` instances.
4. **Pagination**:
   - When the selected tool's `inputSchema` supports `page` and the response reports `pagination.hasMore == True` (or `page < totalPages`), fetch subsequent pages (`page = 2, 3, ...`) up to a defensive cap (`MAX_ADDRESS_PAGES = 20`), deduplicating by `address_id` while preserving rank order.
   - Stop immediately if a subsequent page returns no new addresses or sets `isError=True`.
5. **Building / Society Extraction & Unambiguous Selection**:
   - Every parsed `DeliveryLocation` MUST populate `building_or_society` (deterministically extracted from `formatted_address` by stripping leading unit/flat/floor prefixes and trailing PIN/state/country tokens) and `display_name` (`"<label> — <building_or_society>"` when distinct, else `"<label>"`).
   - `resolve_delivery_location(locations, address_hint)` MUST match in precedence order: exact `address_id` → exact `display_name` / `building_or_society` → substring `building_or_society` → exact `label` → substring `label` / `formatted_address`.
   - Whenever an explicit `address_hint` matches 2 or more distinct `DeliveryLocation` records at the winning match tier (e.g., multiple `"Friends and Family"` or `"Other"` addresses), `resolve_delivery_location` MUST return an ambiguous result with `ambiguous_candidates` rather than silently selecting the first record.

---

## 6. MCP Tool JSON Schema Sanitization Contract (`src/bhookh/mcp/client.py`)

Before filtered MCP tools are handed to any LangChain/LangGraph LLM agent, `load_filtered_platform_tools(platform, session)` MUST sanitize every tool's dict `args_schema` via `sanitize_tool_json_schema(schema)` so remote MCP server schemas remain compatible with strict OpenAPI 3.0 LLM tool-binding validators (including Google GenAI `google.genai.types.Schema`):

1. **Non-string `enum` Normalization**:
   - Whenever any schema object contains `"enum"` with one or more non-string values (for example, Swiggy `search_menu.properties.vegFilter`: `{"type": "number", "enum": [0, 1]}`), strip `"enum"` while **preserving** the original `"type"` so tool invocations still transmit native numeric/boolean values expected by the MCP server.
   - Append `(Allowed values: ...)` to `"description"` if not already present, and populate `"minimum"` / `"maximum"` when all enum entries are numeric (`int` or `float`, excluding `bool`).
2. **Required-Only `anyOf` / `oneOf` Stripping**:
   - Strip `"anyOf"` or `"oneOf"` lists whose entries contain only `"required"` constraints (for example, Swiggy's `[{"required": ["addressId"]}, {"required": ["latitude", "longitude"]}]`), preserving all property schemas and descriptions.
3. **Immutability & Verification Invariant**:
   - Sanitization MUST NOT mutate the original schema dict in place.
   - Unit tests MUST verify that Swiggy's `search_menu`, `search_restaurants`, and `update_food_cart` schemas sanitize cleanly and pass `langchain_google_genai._function_utils.convert_to_genai_function_declarations()` without raising `ValidationError`.
