# Contract: MCP Interceptor & Token-Reduction Middleware

## 1. `load_filtered_platform_tools` (`src/bhookh/mcp/client.py`)

```python
async def load_filtered_platform_tools(
    platform: Platform,
    session: ClientSession,
    *,
    apply_worker_overrides: bool = False,
    cart_snapshot: CartSnapshot | None = None,
    overrides: ToolOverridesConfig | None = None,
) -> list[BaseTool]
```

- Always runs `filter_allowed_tools(platform, raw_tools)` (deny-first `policy.py`).
- Always runs `_sanitize_tool(tool)` (preserves OpenAPI 3.0 compatibility for Google GenAI).
- When `apply_worker_overrides=True`:
  1. Loads `overrides or load_tool_overrides()`.
  2. Excludes tools in `platform_overrides.excluded_tools`.
  3. Replaces `tool.description` only for tools present in `platform_overrides.descriptions`; leaves unrecognized tools unchanged.
  4. Never mutates `tool.args_schema` parameters/types/enums.
- Default `apply_worker_overrides=False` keeps existing callers/tests backward compatible; `_run_live_platform_worker` explicitly passes `apply_worker_overrides=True` and a fresh `CartSnapshot()`.

## 2. `swiggy_structured_content_interceptor` (`src/bhookh/mcp/client.py`)

Backward-compatible factory or optional snapshot binding (`make_swiggy_interceptor(snapshot: CartSnapshot)` while keeping `swiggy_structured_content_interceptor` importable for existing unit tests):

- **`search_menu`** *(existing behavior preserved)*: appends formatted addon `minAddons`/`maxAddons` and `inStock` constraints from `structuredContent`.
- **`update_food_cart`**:
  - On `payload.is_failure`: existing behavior preserved (`isError=True`, explicit error summary).
  - On success: stores returned text in `snapshot.last_cart_text` and resets `snapshot.last_coupon_text = None`.
- **`fetch_food_coupons`**:
  - Strips opaque UUID suffix matching `\s*\(code:\s*[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\)` from text content items.
  - Leaves text untouched when pattern is absent.
- **`apply_food_coupon`**:
  - On success (not `isError` and no failure text): stores returned text in `snapshot.last_coupon_text`.
- **`get_food_cart`**:
  - If the call fails (e.g., `result.isError` or raises an HTTP 429 / rate-limit error) **and** `snapshot.last_cart_text` is populated: returns a synthetic `CallToolResult(isError=False)` combining `last_cart_text`, optional `last_coupon_text`, and a terse note that the follow-up cart refresh was unavailable so the worker uses the captured live totals instead of failing.
  - Otherwise propagates/returns the original result unchanged.

## 3. `TokenReductionMiddleware` (`src/bhookh/agent/middleware.py`)

Subclass of `langchain.agents.middleware.AgentMiddleware` implementing `awrap_model_call(self, request, handler)`.

### Inputs
- `platform: Platform`
- `intent: QueryIntent`
- `cart_snapshot: CartSnapshot | None = None` *(optional, read-only hint to avoid unnecessary extra Swiggy `get_food_cart` transitions)*

### Behavior per Model Call
1. **Stage detection** (`_detect_stage(platform, intent, messages)`):
   - For `CRAVING_DISCOVERY`: keep all live worker tools; only collapse superseded failed coupon attempts.
   - For `SPECIFIC_DISH` / `MULTI_ITEM_MEAL`:
     - Inspect `AIMessage.tool_calls` + matching `ToolMessage` results in order.
     - Determine whether restaurant search succeeded, menu search succeeded, cart update succeeded (and whether the latest cart update failed), coupon fetch ran, and coupon apply succeeded.
     - Select stage-allowed tool names; if filtering would yield `[]` for a non-`SYNTHESIZE` stage (e.g., upstream renamed all tools), fall back to full `request.tools` so the agent is never deadlocked.
     - For `SYNTHESIZE`, pass `tools=[]` (leaving `response_format` bound by `create_agent`).
2. **History compaction** (`_compact_messages(messages, ...)`):
   - Return a shallow-copied list of messages (never mutating `request.messages` or LangGraph state).
   - Replace `ToolMessage.content` with a compact stub only when superseded:
     - Restaurant search (`search_restaurants`, `get_restaurants_for_keyword`) superseded once menu or cart call succeeds.
     - Menu search (`search_menu`, `get_restaurant_menu`, `get_restaurant_menu_by_categories`) superseded **only after** a cart update/create succeeds and no subsequent cart update failed.
     - Failed `apply_food_coupon` attempt superseded once a later `apply_food_coupon` succeeds.
   - Preserve exact `tool_call_id` and message ordering so provider APIs never see orphaned tool messages.
3. Calls `await handler(request.override(messages=compacted, tools=scoped_tools))`.

## 4. Platform Prompts & Payload Serialization (`src/bhookh/agent/nodes.py`)

- `_SWIGGY_SYSTEM_PROMPT`: static Swiggy-only rules (no `{address_label}` interpolation); explicitly instructs using alphanumeric promo code (never UUID), skipping `get_food_cart` when cart + coupon responses already supply subtotal, charges/taxes, discount, and final payable total, and preserving mandatory-addon & `inStock: 0` vs `INVALID_ADDON` rules.
- `_ZOMATO_SYSTEM_PROMPT`: static Zomato-only rules (no `{address_label}` interpolation); instructs trusting `total_amount` from `create_cart` and copying `cart_url` verbatim when present.
- `build_compact_user_payload(parsed_query, selected_loc)`: `json.dumps(..., separators=(",", ":"), ensure_ascii=False)` using `parsed_query.model_dump(mode="json", exclude_none=True, exclude_defaults=True)` with `raw_query` always retained, plus `{"address_id": selected_loc.address_id, "label": selected_loc.display_name}`.
- `build_default_model(...)`: passes `temperature=0` to `init_chat_model`.
