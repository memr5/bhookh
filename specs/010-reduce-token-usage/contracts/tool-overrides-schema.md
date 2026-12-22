# Contract: Tool Overrides Configuration (`src/bhookh/mcp/tool_overrides.json`)

## Purpose

Defines the packaged JSON data file storing per-platform worker tool exclusions and concise `description` overrides without cloning or replacing live MCP `inputSchema` definitions.

## File Location & Loading

- Path: `src/bhookh/mcp/tool_overrides.json` (packaged automatically with `src/bhookh` by Hatchling).
- Loader: `load_tool_overrides(path: Path | None = None) -> ToolOverridesConfig` in `src/bhookh/mcp/overrides.py`.
- Default loader uses `Path(__file__).with_name("tool_overrides.json")` and caches the default result. Passing an explicit `path` bypasses the cache (for unit tests).
- Raises `FileNotFoundError` / `ValueError` / `pydantic.ValidationError` immediately on missing file, invalid JSON, or schema mismatch.

## JSON Structure

```json
{
  "swiggy": {
    "excluded_tools": [
      "get_addresses",
      "get_food_order_details",
      "flush_food_cart"
    ],
    "descriptions": {
      "search_restaurants": "Search Swiggy Food delivery restaurants by query and addressId. Only proceed with availabilityStatus == 'OPEN'.",
      "search_menu": "Search dishes at a restaurant with variants/variantsV2 and addon IDs for update_food_cart. Use restaurantIdOfAddedItem to scope results.",
      "get_restaurant_menu": "Browse a restaurant's menu categories (flags only). Call search_menu for full variant/addon IDs before adding to cart.",
      "update_food_cart": "Replace/update cart items for one restaurant (switching restaurantId clears prior items). Use variants OR variantsV2 matching search_menu, never both; include all [REQUIRED] addon groups as {group_id, choice_id}.",
      "fetch_food_coupons": "List eligible coupons for restaurantId and addressId.",
      "apply_food_coupon": "Apply alphanumeric couponCode (e.g. FLAT150, never a UUID) and return updated pricing, discount, and total.",
      "get_food_cart": "Get current cart breakdown and valid_addons. Treat offers.coupon_applied with coupon_discount=0 as auto-suggested, not applied."
    }
  },
  "zomato": {
    "excluded_tools": [
      "get_saved_addresses_for_user",
      "get_order_tracking_info"
    ],
    "descriptions": {
      "get_restaurants_for_keyword": "Search Zomato restaurants and matching dishes using address_id and keyword.",
      "get_menu_items_listing": "List menu dish names mapped to categories for res_id and address_id.",
      "get_restaurant_menu_by_categories": "Fetch detailed menu items for selected categories, res_id, and address_id.",
      "create_cart": "Create cart for one restaurant with res_id, address_id, items (one variant each), and payment_type. Always trust returned total_amount."
    }
  }
}
```

## Behavioral Guarantees

1. **No schema vendoring**: `args_schema` / `inputSchema` is never present in this file and is always loaded live from the MCP server.
2. **Forward compatibility**: Any allowed tool not listed in `descriptions` keeps its live server description verbatim.
3. **Harmless stale exclusions**: Any name in `excluded_tools` not returned by the server is ignored without error.
4. **Safety boundary unchanged**: `src/bhookh/mcp/policy.py` remains the sole deny-first security filter and runs *before* worker exclusions.
