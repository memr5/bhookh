# Quickstart Validation Guide: Reduce Token Usage (`010-reduce-token-usage`)

## Prerequisites

- Python 3.12+ with `uv` dependencies installed (`uv sync --extra dev`)
- Valid `.env` with `GOOGLE_API_KEY` (and `MODEL`, e.g., `google_genai:gemini-3.5-flash-lite`) for live benchmark verification only
- Authenticated Swiggy Food and Zomato MCP sessions (`~/.config/bhookh/tokens.json`) for live benchmark verification only

## 1. Automated Quality Gates (Offline, Deterministic)

Run from repository root after implementation:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

**Expected outcome**: All tests and static checks pass with zero errors.

## 2. Offline Verification Scenarios

1. **Tool overrides & drift safety** (see [tool-overrides-schema.md](./contracts/tool-overrides-schema.md)):
   - Excludes `get_addresses`, `get_food_order_details`, `flush_food_cart` (Swiggy) and `get_saved_addresses_for_user`, `get_order_tracking_info` (Zomato) when `apply_worker_overrides=True`.
   - Leaves `policy.py` and `fetch_saved_addresses()` behavior unchanged.
   - Replaces descriptions for known tools without modifying live `args_schema` parameters/types/enums.
   - Leaves an unrecognized new allowed tool's live server description intact.
   - Fails fast on malformed JSON or unknown keys in the overrides file.
2. **Coupon UUID stripping & late 429 quote preservation** (see [middleware-and-interceptor.md](./contracts/middleware-and-interceptor.md)):
   - Strips ` (code: <uuid>)` from Swiggy `fetch_food_coupons` text; leaves non-UUID text unchanged.
   - Returns captured cart/coupon quote when a late `get_food_cart` raises/returns HTTP 429 after a successful cart/coupon update.
3. **History compaction & stage-scoped tool binding**:
   - Compacts restaurant search once menu search runs; keeps menu details intact when cart update fails; compacts menu search after cart update succeeds; collapses failed coupon attempts after a later success.
   - Keeps `AIMessage`/`ToolMessage` pairing valid.
   - Exposes `tools=[]` during final `SYNTHESIZE` stage while keeping structured output working.
   - Falls back safely to full live tools if a stage filter matches zero tools.
4. **Prompts, compact inputs, and slim output schemas**:
   - Swiggy and Zomato system prompts are static (no address interpolation) and platform-specific.
   - User payload JSON is compact with `exclude_none=True, exclude_defaults=True` while preserving `raw_query`.
   - `SinglePlatformQuoteOutput` and `CravingCandidatesOutput` omit `resolved_address_label` and `address_clarification` and map cleanly to `PlatformWorkerOutput`.

## 3. Live Before/After Benchmark

Re-run the token benchmark script against `"I want BMT from Subway"` and compare against the saved baseline (`121,248` total tokens, `11` LLM calls, Swiggy HTTP 429):

```bash
uv run python /home/meet.ranoliya/.gemini/antigravity/brain/53c96c52-72c3-4867-a6ec-f9080271e1dc/scratch/benchmark_baseline.py
```

**Expected outcome**:
- Total tokens drop by **≥60%** vs `121,248` (target `~30,000–48,000` tokens for a full two-platform quote).
- Swiggy tool definition chars drop from `24,314` → `≤14,000`; Zomato from `10,703` → `≤8,500`.
- Swiggy applies the alphanumeric promo code on the first attempt and completes with a valid quote (no lost result on late `get_food_cart` 429).
- Total LLM calls across the workflow are `≤9`.
