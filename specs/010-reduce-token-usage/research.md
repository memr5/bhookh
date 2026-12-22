# Research: Reduce Token Usage (`010-reduce-token-usage`)

## Baseline Measurements

Live benchmark for `"I want BMT from Subway"` (`google_genai:gemini-3.5-flash-lite`, captured prior to changes):
- **Total**: `121,248` tokens (`119,887` input, `1,361` output, `95,691` cache read = 79.8%)
- **Calls / Latency**: `11` LLM calls, `8` tool calls, `30.3s`
- **By node**:
  - `parse_query`: `393` tokens (`1` call)
  - `swiggy_node`: `105,211` tokens (**86.8%**, `7` calls) — ended in HTTP 429 on `get_food_cart`
  - `zomato_node`: `15,644` tokens (**12.9%**, `3` calls)
- **Live MCP tool catalog sizes**:
  - Swiggy: `20` total, `10` allowed (`14,419` desc chars + `9,895` sanitized schema chars = `24,314` chars)
  - Zomato: `10` total, `6` allowed (`4,440` desc chars + `6,263` sanitized schema chars = `10,703` chars)

## Technical Decisions

### 1. Packaged JSON Override File (`src/bhookh/mcp/tool_overrides.json`)

- **Decision**: Store worker-excluded tool names and concise `description` overrides in `src/bhookh/mcp/tool_overrides.json`, loaded and validated once with Pydantic v2 (`ToolOverridesConfig`) via `importlib.resources` / `Path(__file__).with_name("tool_overrides.json")` (cached with `functools.lru_cache`). Keep `inputSchema` strictly live from `load_mcp_tools(...)`.
- **Rationale**: Separates editable prose/config from `src/bhookh/mcp/client.py` logic, avoids Python lint/line-length friction, works regardless of `cwd` because `pyproject.toml` packages `src/bhookh` via Hatchling, and preserves automatic compatibility when Swiggy/Zomato add or rename parameters or tools.
- **Alternatives considered**:
  - *Hardcoded Python dicts in `client.py`*: Rejected — bloats source code and mixes data with transport logic.
  - *Vendoring full cloned JSON `inputSchema`s*: Rejected — drifts silently when external MCPs change parameter shapes.
  - *Generic `call_tool(name, args)` meta-tool or lazy `describe_tool`*: Rejected — loses native provider constrained decoding (risking nested `update_food_cart` errors on flash-lite models) or adds extra round-trips that replay history and increase HTTP 429 risk.

### 2. Worker-Level Tool Exclusion Separate from Deny-First Safety Policy

- **Decision**: Apply `excluded_tools` from `tool_overrides.json` inside `load_filtered_platform_tools(...)` *after* `filter_allowed_tools(platform, raw_tools)`. Do **not** remove `*address*` or change `src/bhookh/mcp/policy.py`.
- **Rationale**: `src/bhookh/mcp/addresses.py` relies on `is_tool_allowed` for pre-lookup address resolution (`get_addresses` / `get_saved_addresses_for_user`). Keeping safety policy untouched enforces Constitution Principle III while dropping `get_addresses`, `get_food_order_details`, `flush_food_cart` (Swiggy) and `get_saved_addresses_for_user`, `get_order_tracking_info` (Zomato) from the LLM worker tool list.
- **Alternatives considered**:
  - *Tightening `ALLOWED_TOOL_PATTERNS` in `policy.py`*: Rejected — breaks `fetch_saved_addresses` or risks rejecting legitimate new read-only tools.

### 3. Idiomatic `AgentMiddleware.awrap_model_call` for History Compaction & Stage-Scoped Tool Exposure

- **Decision**: Use `langchain 1.7.0`'s built-in `AgentMiddleware.awrap_model_call(request, handler)` with `request.override(messages=..., tools=...)` inside `create_agent(..., middleware=[...])`.
- **Rationale**: Verified against installed `langchain 1.7.0` (`langchain.agents.factory.create_agent`):
  - `request.tools` contains **only** the MCP tools (structured-output tools for `ToolStrategy` are added dynamically by `create_agent` *outside* `request.tools`). Therefore `request.override(tools=stage_tools)` cleanly scopes action tools—and passing `tools=[]` removes all action tools during final quote synthesis without breaking `response_format`.
  - Returning a modified `messages` list via `request.override(messages=compacted)` preserves full raw messages in LangGraph state (useful for debugging/fallback) while sending compacted stubs to the LLM on subsequent turns.
  - Strictly preserves `AIMessage(tool_calls)` ↔ `ToolMessage(tool_call_id)` pairing by rewriting only `ToolMessage.content` (never deleting a single half of a pair).
- **Alternatives considered**:
  - *Custom LangGraph `StateGraph` loop*: Rejected — duplicates `create_agent` tool-calling/structured-output plumbing (violates Principle I).
  - *Replacing ReAct loop with deterministic Python macro pipeline*: Deferred / out of scope — too tightly coupled to undocumented external MCP response formats.
  - *Built-in `SummarizationMiddleware`*: Rejected — invokes an extra LLM call to summarize instead of deterministic zero-token stubbing.

### 4. Stage Transitions & Conservative Compaction Rules

- **Decision**: Derive `LookupStage` deterministically from the existing `messages` list on each `awrap_model_call` (zero extra state keys), parameterized by `intent: QueryIntent`:
  - **`SPECIFIC_DISH` / `MULTI_ITEM_MEAL`**:
    - Swiggy: `DISCOVER` (`search_restaurants`) → `MENU` (`search_menu`, `get_restaurant_menu`) → `CART` (`update_food_cart`, `get_food_cart`) → `COUPONS` (`fetch_food_coupons`, `apply_food_coupon`, `get_food_cart`) → `SYNTHESIZE` (`[]`). Also allow fallback staying in `CART` with `search_menu` uncompacted whenever the latest `update_food_cart` call returned an error (`status == "error"` or failure text) so addon retries keep full customization metadata.
    - Zomato: `DISCOVER` (`get_restaurants_for_keyword`) → `MENU` (`get_menu_items_listing`, `get_restaurant_menu_by_categories`, `create_cart`) → `CART` (`create_cart`) → `SYNTHESIZE` (`[]`).
    - **Compaction rules**:
      - `search_restaurants` / `get_restaurants_for_keyword`: compact to a short stub **once** a menu or cart tool call has succeeded.
      - `search_menu` / `get_restaurant_menu` / `get_restaurant_menu_by_categories`: keep **verbatim** until a cart update/create succeeds; compact to a short stub once `update_food_cart` / `create_cart` has succeeded.
      - Failed `apply_food_coupon` `ToolMessage`s: collapse to a 1-line stub once a subsequent `apply_food_coupon` call succeeds.
  - **`CRAVING_DISCOVERY`**: Keep discovery/menu/cart tools available together and defer restaurant/menu compaction while exploring candidates (only collapse failed coupon attempts and keep tool defs trimmed).
- **Rationale**: Avoids brittle parsing of undocumented MCP JSON/text; only uses tool names and `ToolMessage.status` / existing interceptor error flags. Worst case if a platform changes output shape: the stub says `"[Prior <tool_name> result compacted after <next_stage> succeeded]"` and never crashes.
- **Alternatives considered**:
  - *Hard-evicting `ToolMessage`s immediately*: Rejected — breaks Gemini/LangChain tool-call pairing and breaks addon retries when `update_food_cart` fails.

### 5. Swiggy Coupon UUID Stripping & Last-Successful-Quote Snapshot

- **Decision**:
  1. In `swiggy_structured_content_interceptor`, for `fetch_food_coupons` responses, strip only the misleading ` (code: <uuid>)` substring via a strict UUID regex (`\s*\(code:\s*[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\)`), leaving all other text untouched if absent.
  2. Maintain a tiny per-worker `QuoteSnapshotTracker` object passed into `swiggy_structured_content_interceptor` (created fresh per `_run_live_platform_worker` invocation) that captures the latest successful `update_food_cart` / `apply_food_coupon` response text (and optional `structuredContent` summary). If `get_food_cart` fails with a rate limit (HTTP 429) or the worker raises `RateLimit`/transient failure after a successful cart/coupon update, return a synthetic `ToolMessage` / fallback `PlatformQuote` note instructing/returning the captured quote rather than discarding Swiggy entirely.
- **Rationale**: In the baseline benchmark, Swiggy hit HTTP 429 on `get_food_cart` *after* `apply_food_coupon` had already succeeded (`Discount: -₹150`, `New total: ₹213`). Both the UUID regex and snapshot tracker are safe no-ops if Swiggy changes format.
- **Alternatives considered**:
  - *Auto-calling `apply_food_coupon` inside the interceptor*: Rejected — violates Principle I/II (hidden side effects inside a read interceptor) and couples to undocumented coupon payload structure.

### 6. Split Static System Prompts, Compact User Input, Slim Output Schemas, `temperature=0`

- **Decision**:
  1. Split `_PLATFORM_WORKER_SYSTEM_PROMPT` into static `_SWIGGY_SYSTEM_PROMPT` and `_ZOMATO_SYSTEM_PROMPT` constants with zero `address_label` interpolation (keeps cache prefix identical across user addresses and removes cross-platform noise). Add explicit rules: Swiggy alphanumeric promo code (never UUID), skip redundant `get_food_cart` when subtotal/taxes/discount/payable are already present.
  2. Serialize `user_payload` with `json.dumps(..., separators=(",", ":"), ensure_ascii=False)` using `exclude_none=True, exclude_defaults=True` on `FoodQuery` (always retaining `raw_query`), and sending only `{"address_id": ..., "label": ...}` for `selected_address`.
  3. Define slim LLM response schemas:
     - `SinglePlatformQuoteOutput(quote: PlatformQuote | None = None)` for `SPECIFIC_DISH` / `MULTI_ITEM_MEAL`.
     - `CravingCandidatesOutput(candidates: list[PlatformQuote] = Field(default_factory=list))` for `CRAVING_DISCOVERY`.
     - Convert either into the existing public `PlatformWorkerOutput` in Python (filling `resolved_address_label = selected_loc.display_name`).
  4. Pass `temperature=0` in `build_default_model()` (verified `temperature` is a field on `ChatGoogleGenerativeAI`). Wait: check if all `init_chat_model` providers support `temperature=0` — yes, standard parameter across Google GenAI, OpenAI, and Anthropic chat models (and keep `build_default_model` simple; don't add speculative provider-branching).
- **Rationale**: Directly eliminates ~4,000+ chars/turn of cross-platform prompt/schema overhead, improves implicit cache reuse across addresses, and eliminates non-deterministic UUID/schema formatting errors.
- **Alternatives considered**:
  - *Explicit Gemini `cached_content` API*: Rejected — adds cache-creation latency and provider-specific code for only ~3–5 turns per request; implicit caching already achieves ~80% hits.

## Dependencies

No new third-party dependencies required. All capabilities use existing packages (`langchain 1.7.0`, `langgraph 1.3.4`, `langchain-google-genai 4.6.0`, `langchain-mcp-adapters 0.3.2`, `pydantic v2`).
