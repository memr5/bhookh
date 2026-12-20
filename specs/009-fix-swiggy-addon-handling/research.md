# Research: Fix Customizable Item Cart Lookup on Swiggy

**Feature**: `009-fix-swiggy-addon-handling` | **Date**: 2026-12-21

## Root Cause Confirmed via Live Trace

1. Query `"I want a BMT from Subway"` parsed cleanly to `intent="specific_dish"`, `restaurant_name="Subway"`, `items=[{name: "BMT", quantity: 1}]`.
2. `search_restaurants("Subway")` returned Subway (`id: "1398251"`, `University Balewadi`, `1.3 km`, `OPEN`).
3. `search_menu("BMT", restaurantIdOfAddedItem="1398251")` returned `B.m.t Sandwich` (`menu_item_id: "204032944"`, `inStock: 1`, `₹309`, `variantsV2` `15cm`/`30cm`).
   - Plain-text output omitted `minAddons` / `maxAddons`.
   - `structuredContent.items[0].addons` showed 4 mandatory groups for `15cm` (`minAddons: 1`):
     - `314224077` `Choice Of Bread 15cm` (`min=1, max=1`)
     - `314224078` `Choice Of Preparation 15cm` (`min=1, max=1`)
     - `314224079` `Choice Of Vegetable` (`min=1, max=9`)
     - `314224080` `Choice Of Sauces` (`min=1, max=3`)
4. `update_food_cart` without all 4 mandatory `15cm` addon groups returned `isError: False`, text `"Cart updated.\nCart is empty."`, and `structuredContent: {"statusCode": 1, "errorCodes": ["INVALID_ADDON"], "successful": false, ...}`.
5. With all 4 mandatory `15cm` addon groups (one ₹0 choice each), `update_food_cart` returned `statusCode: 0`, `CART_UPDATED_SUCCESSFULLY`.

## Evaluated Approaches

### Prompt-Only Approach (Tried & Rejected)
- Reverted interceptor and instructed the LLM to retry once with one ₹0 option per applicable group and report `platform_error` if still empty.
- **Live result**: Error classification improved (`platform_error` instead of false `out_of_stock`), but Swiggy cart addition **still failed** because the LLM could not see `minAddons` or `INVALID_ADDON`.

### Chosen Approach: Swiggy `ToolCallInterceptor` + Focused Prompt Rules
- Uses `langchain_mcp_adapters`'s built-in `load_mcp_tools(..., tool_interceptors=[...])` hook strictly for `Platform.SWIGGY`.
- Zero new dependencies; Zomato untouched.
- **Live result (2/2 runs)**: Swiggy returned `status: "available"`, `B.m.t Sandwich [15cm]`, coupon `FLAT150` (-₹150.00), final **₹213.00** (cheaper than Zomato's ₹298.00 / ₹305.00).
