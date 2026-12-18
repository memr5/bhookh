# Feature Specification: Strip Unsupported `additionalProperties` from MCP Tool Schemas

**Feature Branch**: `004-strip-additional-properties`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "to strip `additionalProperties`"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Clean Tool Schema Sanitization Without `additionalProperties` Warnings (Priority: P1)

As a user running `bhookh compare` or `bhookh chat`, I want MCP tool schemas to have unsupported `additionalProperties` keywords stripped before tool binding so the CLI output is not flooded with repeated `Key 'additionalProperties' is not supported in schema, ignoring` warnings on every run.

**Why this priority**: Every comparison run currently emits 15+ repeated schema warnings to stderr from Swiggy and Zomato MCP tool definitions, cluttering CLI output and obscuring real diagnostics.

**Independent Test**: Sanitize an MCP tool JSON schema containing top-level and nested `additionalProperties` (boolean and object forms), bind/convert the sanitized tool for the model provider, and verify zero `additionalProperties` keys remain and zero schema-unsupported warnings are logged.

**Acceptance Scenarios**:

1. **Given** an MCP tool schema containing `"additionalProperties": false` at the top level and inside nested object/array item definitions, **When** the schema is sanitized, **Then** all `additionalProperties` schema keywords are removed without mutating the original schema.
2. **Given** an MCP tool schema containing `"additionalProperties": {"type": "string"}` (object-valued `additionalProperties`), **When** the schema is sanitized, **Then** the `additionalProperties` keyword is removed cleanly and tool conversion emits zero warnings.
3. **Given** a tool schema that defines a legitimate tool parameter inside `properties` named `"additionalProperties"`, **When** the schema is sanitized, **Then** the parameter entry under `properties` is preserved while schema-level `additionalProperties` keywords are stripped.

### Edge Cases

- What happens when `additionalProperties` appears inside deeply nested `items`, `properties`, `anyOf`, `oneOf`, or `$defs` schema nodes? Recursive sanitization removes all schema-level `additionalProperties` keys at every depth.
- What happens when an existing schema has non-string `enum` values or required-only `anyOf`/`oneOf` combiners alongside `additionalProperties`? All existing sanitization rules continue to work identically.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST strip all schema-level `additionalProperties` keywords (whether boolean or dict/schema valued) recursively from copied MCP tool JSON schemas before binding tools to the language model.
- **FR-002**: System MUST NOT mutate the original input schema dictionary in place.
- **FR-003**: System MUST NOT strip a legitimate tool parameter inside a `properties` map that happens to be named `additionalProperties` (or another schema keyword).
- **FR-004**: System MUST preserve all existing schema sanitization behaviors (non-string `enum` normalization, required-only `anyOf`/`oneOf` removal, string `enum` preservation, and typed `anyOf`/`oneOf` preservation).
- **FR-005**: Converting sanitized MCP tools to Gemini function declarations MUST emit zero `Key 'additionalProperties' is not supported in schema, ignoring` warnings.

### Key Entities

- **MCP Tool Schema**: JSON Schema dictionary describing a platform MCP tool's input parameters (`args_schema`), sanitized into a provider-compatible deep copy prior to model tool binding.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Zero `Key 'additionalProperties' is not supported in schema, ignoring` warnings are emitted when converting sanitized Swiggy and Zomato MCP tool schemas.
- **SC-002**: 100% of existing and new MCP client schema sanitization unit tests pass with zero regressions.

## Assumptions

- Scope is strictly stripping `additionalProperties` in MCP tool schema sanitization (other upstream warnings such as `google-genai`'s non-text parts warning are out of scope for this feature).
- Removing `additionalProperties` does not alter MCP server-side parameter validation, since the remote MCP server validates incoming tool calls independently.
