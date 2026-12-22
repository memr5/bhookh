# Data Model: Reduce Token Usage (`010-reduce-token-usage`)

## 1. Capability Override Configuration (`src/bhookh/mcp/overrides.py` & `tool_overrides.json`)

### `PlatformToolOverrides` (Pydantic v2, `frozen=True`, `extra="forbid"`)

Represents worker-level overrides for a single platform inside `tool_overrides.json`.

| Field | Type | Default | Constraints | Purpose |
|---|---|---|---|---|
| `excluded_tools` | `tuple[str, ...]` | `()` | Tool names stripped of surrounding whitespace; non-empty | MCP tool names hidden from the LLM worker tool list (never weakens `policy.py`). |
| `descriptions` | `dict[str, str]` | `{}` | Keys non-empty tool names; values non-empty concise strings | Replaces only `tool.description` in memory; live `inputSchema` is untouched. |

### `ToolOverridesConfig` (Pydantic v2, `frozen=True`, `extra="forbid"`)

Top-level validated representation of `src/bhookh/mcp/tool_overrides.json`.

| Field | Type | Default | Constraints | Purpose |
|---|---|---|---|---|
| `swiggy` | `PlatformToolOverrides` | `PlatformToolOverrides()` | Strict schema (`extra="forbid"`) | Overrides for `Platform.SWIGGY`. |
| `zomato` | `PlatformToolOverrides` | `PlatformToolOverrides()` | Strict schema (`extra="forbid"`) | Overrides for `Platform.ZOMATO`. |

**Validation & Fail-Fast Rules**:
- Invalid JSON, missing file, wrong value types, or unknown top-level/platform keys raise `ValueError` / `ValidationError` immediately when loaded.
- Unknown tool names returned by the live MCP server fall back to their original server-provided `description`.
- Excluded tool names absent from the live MCP server are harmless no-ops.

---

## 2. Lookup Stage & Compaction State (`src/bhookh/agent/middleware.py`)

### `LookupStage` (`StrEnum`)

Derived purely from existing conversation `messages` on each model call (no custom LangGraph state field required).

| Value | Trigger Condition | Exposed Tools (Swiggy) | Exposed Tools (Zomato) |
|---|---|---|---|
| `DISCOVER` | No successful restaurant/menu/cart tool call yet | `search_restaurants` | `get_restaurants_for_keyword` |
| `MENU` | Restaurant search succeeded, no successful cart update yet (or latest cart update failed) | `search_menu`, `get_restaurant_menu`, `update_food_cart`, `get_food_cart` | `get_menu_items_listing`, `get_restaurant_menu_by_categories`, `create_cart` |
| `COUPONS` | Cart update succeeded, coupons not yet applied / finalized | `fetch_food_coupons`, `apply_food_coupon`, `get_food_cart`, `update_food_cart` | `create_cart` |
| `SYNTHESIZE` | Cart and coupon steps complete (or coupon application succeeded and totals are present) | `[]` (action tools cleared; `response_format` still bound) | `[]` (action tools cleared; `response_format` still bound) |

*(For `QueryIntent.CRAVING_DISCOVERY`, all non-excluded worker tools remain available and discovery/menu compaction is deferred so multi-candidate evaluation is never truncated.)*

*(Safety fallback for stage scoping: if a stage's preferred tool list matches zero live tools — e.g., an upstream platform renamed every tool in that stage — expose all non-excluded live tools instead of an empty list.)*

### `Compacted History Stub` (Plain `str` replacing `ToolMessage.content`)

In-memory request-only replacement applied via `request.override(messages=...)` without mutating stored state:
- **Superseded restaurant search**: `"[Compacted: prior {tool_name} result superseded; selected restaurant id={res_id_if_found}]"`
- **Superseded menu search** *(only after cart update succeeds)*: `"[Compacted: prior {tool_name} result superseded after cart update succeeded]"`
- **Superseded failed coupon attempt** *(only after a later coupon call succeeds)*: `"[Compacted: prior failed {tool_name} attempt superseded by later success]"`

Invariants:
- Never removes or reorders `AIMessage` or `ToolMessage` objects; preserves exact `tool_call_id` pairing.
- Never mutates the original LangGraph state history.

---

## 3. Last Successful Quote Snapshot (`src/bhookh/mcp/client.py`)

### `CartSnapshot` (lightweight dataclass or Pydantic model, internal per-worker instance)

Created fresh for each `_run_live_platform_worker` call and passed into `swiggy_structured_content_interceptor`.

| Field | Type | Default | Purpose |
|---|---|---|---|
| `last_cart_text` | `str \| None` | `None` | Latest successful `update_food_cart` response text (item total, delivery, taxes, TO PAY). |
| `last_coupon_text` | `str \| None` | `None` | Latest successful `apply_food_coupon` response text (coupon code, discount, new total). |
| `has_cart_url` | `bool` | `False` | Whether a captured cart response already contained a URL/deep link. |

**State Transitions**:
1. On successful `update_food_cart`: record `last_cart_text`, reset `last_coupon_text = None` (cart contents changed).
2. On successful `apply_food_coupon`: record `last_coupon_text`.
3. On failed `get_food_cart` when `last_cart_text` is set: return a non-fatal `CallToolResult` (`isError=False`) containing the captured `last_cart_text` + `last_coupon_text` + a terse note that the follow-up cart refresh was rate-limited/unavailable so the LLM uses the existing live quote rather than failing the platform.

---

## 4. Slim Worker Output Schemas (`src/bhookh/agent/nodes.py`)

Existing public `PlatformWorkerOutput` remains unchanged for callers and tests (`PlatformFetcherFn`). Internal live worker binds tighter schemas via `response_format`:

### `SinglePlatformQuoteOutput` (for `SPECIFIC_DISH`, `MULTI_ITEM_MEAL`)

| Field | Type | Default | Purpose |
|---|---|---|---|
| `quote` | `PlatformQuote \| None` | `None` | Single restaurant quote; drops `resolved_address_label`, `address_clarification`, and `candidates`. |

### `CravingCandidatesOutput` (for `CRAVING_DISCOVERY`)

| Field | Type | Default | Purpose |
|---|---|---|---|
| `candidates` | `list[PlatformQuote]` | `[]` | Candidate quotes; drops `resolved_address_label`, `address_clarification`, and `primary_quote`. |

Both convert cleanly into `PlatformWorkerOutput` with `resolved_address_label=selected_loc.display_name` in Python.
