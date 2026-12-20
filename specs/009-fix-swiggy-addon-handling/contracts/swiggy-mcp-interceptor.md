# Contract: Swiggy MCP Structured Content Interceptor

**Feature**: `009-fix-swiggy-addon-handling` | **Date**: 2026-12-21

## Scope

`swiggy_structured_content_interceptor` is registered in `load_filtered_platform_tools(platform, session)` **only** when `platform is Platform.SWIGGY`.

## Pass-Through Rules

Return `result` unmodified when:
- `result` is not a `CallToolResult` or `result.isError` is `True`.
- `result.structuredContent` is not a `dict`.
- `request.name` is neither `"search_menu"` nor `"update_food_cart"`.

## Tool-Specific Contracts

### `search_menu`
- Appends a `TextContent` block summarizing `inStock` and each addon group as `[REQUIRED]` (`min >= 1`) or `[optional]` with `groupId`, `groupName`, `min`, and `max`.
- Preserves original `content` blocks, `structuredContent`, and `isError=False`.

### `update_food_cart`
- Parses `structuredContent` with `_CartErrorPayload`.
- If `is_failure` is `False`: passes through unchanged.
- If `is_failure` is `True`: returns `CallToolResult(isError=True)` with explicit text containing `statusCode`, `errorCodes`, `statusMessage`, `titleMessage`, and an `INVALID_ADDON` hint to supply every `[REQUIRED]` (`min >= 1`) addon group as `{group_id, choice_id}` pairs (snake_case).
