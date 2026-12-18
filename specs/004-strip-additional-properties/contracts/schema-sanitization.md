# Interface Contract: MCP Tool Schema Sanitization (`bhookh.mcp.client`)

**Feature**: `004-strip-additional-properties`
**Date**: 2026-12-19

## Public Function Signature (Unchanged)

```python
def sanitize_tool_json_schema(schema: dict[str, Any]) -> dict[str, Any]: ...
```

## Behavioral Contract

1. **Immutability**: Returns a deep copy of `schema`; the caller's input dict is never mutated.
2. **`additionalProperties` Removal**:
   - Removes `"additionalProperties"` from the top-level schema node and all nested schema nodes (including inside `properties.<param>`, `items`, `anyOf`, `oneOf`, `$defs`, etc.), regardless of whether its value is `bool` or `dict`.
   - Does **not** remove a parameter entry inside a `"properties"` mapping whose parameter name happens to be `"additionalProperties"`.
3. **Backward Compatibility**:
   - Preserves all existing sanitization rules for non-string `enum` values and required-only `anyOf`/`oneOf` combiners.
4. **Zero Gemini Conversion Warnings**:
   - Passing a `StructuredTool` with `args_schema=sanitize_tool_json_schema(raw_schema)` to `langchain_google_genai._function_utils.convert_to_genai_function_declarations()` emits zero `WARNING` records matching `"Key 'additionalProperties' is not supported in schema, ignoring"`.
