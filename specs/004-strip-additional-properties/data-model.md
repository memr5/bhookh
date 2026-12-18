# Data Model: Strip Unsupported `additionalProperties` from MCP Tool Schemas

**Feature**: `004-strip-additional-properties`
**Date**: 2026-12-19

## Entities

### `MCPToolSchema` (`dict[str, Any]` — `BaseTool.args_schema`)

JSON Schema dictionary describing an MCP tool's input parameters, transformed by `sanitize_tool_json_schema()` into a provider-compatible deep copy.

**Sanitization Rules (Applied Recursively to Every Schema Node)**:

| Schema Keyword | Input Form | Sanitized Output | Notes |
| :--- | :--- | :--- | :--- |
| `additionalProperties` | `bool` (`False`/`True`) or `dict` (sub-schema) | Removed (`node.pop("additionalProperties", None)`) | Removed on schema nodes only; never removed when it is a parameter name key inside a `"properties"` mapping |
| `enum` (existing) | `list` containing any non-`str` item | Removed; `(Allowed values: ...)` appended to `description`; `minimum`/`maximum` added for numeric non-bool enums | Existing behavior preserved |
| `anyOf` / `oneOf` (existing) | Non-empty `list` of `{"required": ...}` dicts | Removed | Typed `anyOf`/`oneOf` unions preserved |
| `properties` | `dict[str, dict[str, Any]]` | Mapping keys preserved verbatim; each property's schema dict recursively sanitized | Prevents parameter names from colliding with schema keywords |
| Nested containers (`items`, `anyOf`, `oneOf`, `$defs`, etc.) | `dict` or `list` | Recursively sanitized | Ensures `additionalProperties` is stripped at all depths |
