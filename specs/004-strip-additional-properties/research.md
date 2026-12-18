# Research: Strip Unsupported `additionalProperties` from MCP Tool Schemas

**Feature**: `004-strip-additional-properties`
**Date**: 2026-12-19

## 1. Warning Origin

- **Decision**: Strip schema-level `"additionalProperties"` inside `_sanitize_schema_node()` in `src/bhookh/mcp/client.py`.
- **Rationale**:
  - Verified during live `bhookh compare` execution: `langchain_google_genai/_function_utils.py:134` (`_format_json_schema_to_gapic`) logs `Key 'additionalProperties' is not supported in schema, ignoring` for every occurrence of `"additionalProperties"` in a tool's JSON Schema because `"additionalProperties"` is not in `_ALLOWED_SCHEMA_FIELDS_SET`.
  - Verified `FoodQuery.model_json_schema()` and `PlatformWorkerOutput.model_json_schema()` contain 0 occurrences of `additionalProperties`; all 15 warnings come from remote Swiggy and Zomato MCP tool `args_schema` dicts loaded by `load_filtered_platform_tools()`.
  - `src/bhookh/mcp/client.py` already owns MCP tool JSON Schema sanitization for Google GenAI compatibility (`sanitize_tool_json_schema()` / `_sanitize_schema_node()`), making it the exact right seam.
- **Alternatives considered**:
  - Silencing the `langchain_google_genai._function_utils` logger: Hides real schema warnings if future MCP tools introduce other unsupported schema constructs.
  - Fixing in `agent/nodes.py`: Duplicates schema handling outside `bhookh.mcp.client`.

## 2. Preserving Property Names Inside `"properties"` Maps

- **Decision**: When recursing in `_sanitize_schema_node(node)`, handle `key == "properties"` explicitly by recursing into `value.values()` (each property's schema dict) rather than treating the `"properties"` map itself as a JSON Schema node.
- **Rationale**:
  - Calling `node.pop("additionalProperties", None)` on a schema node removes the JSON Schema keyword `additionalProperties` at any nesting depth (`items`, `properties.<name>`, `anyOf`, `oneOf`, `$defs`, etc.) while guaranteeing a legitimate tool parameter literally named `"additionalProperties"` inside `"properties"` is never deleted.
  - Also avoids accidentally running `enum`/`anyOf`/`oneOf` keyword checks against parameter names inside `"properties"`.
- **Alternatives considered**:
  - Blindly recursing `for value in node.values()` and calling `node.pop("additionalProperties", None)`: Could delete a tool parameter named `"additionalProperties"` if a remote MCP tool ever defined one.
