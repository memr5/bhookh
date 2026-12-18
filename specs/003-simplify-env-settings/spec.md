# Feature Specification: Simplified Environment Settings Loading

**Feature Branch**: `003-simplify-env-settings`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "I think we can easily load env file through a pydantic model
- Let's use that for the settings
- Right now we are supporting a lot of fallbacks for .env file, let's not over complicate it and keep it simple"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Single-Step Settings Loading from `.env` and Environment (Priority: P1)

As a user running any `bhookh` command, I want application settings and provider credentials to be loaded directly by a single, validated configuration model from my shell environment and a `.env` file in the current working directory, so configuration behaves consistently without a separate startup loader or complex discovery rules.

**Why this priority**: Replacing the split startup-loader and manual environment-reading flow with one unified, validated settings model is the core simplification requested by the user.

**Independent Test**: Create a `.env` file in the current working directory containing `CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, and `GOOGLE_API_KEY`, run a `bhookh` command in a clean shell without exported variables, and verify that every setting and credential is resolved accurately.

**Acceptance Scenarios**:

1. **Given** a `.env` file in the current working directory defining project settings (`CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`) and a provider API key (`GOOGLE_API_KEY`), **When** the user runs any `bhookh` command with none of those variables set in the shell, **Then** all settings and provider credentials are loaded from the `.env` file.
2. **Given** no `.env` file exists in the current working directory, **When** the user runs a `bhookh` command, **Then** the application starts normally using shell environment variables and built-in defaults without errors or warnings.
3. **Given** a `.env` file in the current working directory where optional keys are empty or omitted, **When** the user runs a `bhookh` command, **Then** built-in defaults apply cleanly for those settings.

---

### User Story 2 - Simple, Predictable `.env` Lookup Without Fallback Chains (Priority: P1)

As a user or maintainer, I want `.env` loading to follow one simple rule—reading `.env` from the current working directory only—without searching parent directories or maintaining custom path-override and error-fallback logic, so configuration behavior is immediately obvious and easy to reason about.

**Why this priority**: Eliminating multi-step `.env` discovery fallbacks directly addresses over-complication and prevents surprising behavior where a distant parent directory's `.env` silently alters a run.

**Independent Test**: Place a `.env` file in a parent directory while running `bhookh` from a child subdirectory that has no `.env` file, and verify that the parent `.env` is ignored and built-in defaults (or shell variables) are used instead.

**Acceptance Scenarios**:

1. **Given** a `.env` file exists in a parent directory but not in the current working directory, **When** the user runs a `bhookh` command from the child directory, **Then** the parent `.env` file is not loaded and built-in defaults or shell environment variables are used.
2. **Given** a `.env` file exists in the current working directory, **When** the user runs a `bhookh` command from that directory, **Then** that `.env` file is loaded directly without requiring any separate pre-load step.

---

### User Story 3 - Predictable Precedence and Safe Validation (Priority: P2)

As a user or developer running one-off overrides or automated tests, I want explicit CLI flags and shell environment variables to always take precedence over `.env` values, and I want malformed configuration values to be caught consistently without ever exposing secrets.

**Why this priority**: Preserving clear precedence and secret safety ensures the simplified settings model does not regress daily CLI workflows, one-off overrides, or test isolation.

**Independent Test**: Set `MODEL` in `.env`, override it via a shell environment variable (and separately via `--model`), and verify the higher-precedence value wins in each case; also verify that automated tests remain isolated from any `.env` file in the repository root.

**Acceptance Scenarios**:

1. **Given** a setting is defined in both the local `.env` file and the shell environment, **When** the user runs a `bhookh` command, **Then** the shell environment value takes precedence over the `.env` file value.
2. **Given** `MODEL` is defined in `.env` and/or the shell environment, **When** the user passes `--model` on the command line, **Then** the CLI flag value takes precedence over both.
3. **Given** a developer has a personal `.env` file in the repository root, **When** automated tests run, **Then** tests remain isolated and deterministic without picking up personal `.env` values unless a test explicitly creates its own `.env`.

---

### Edge Cases

- What happens when the `.env` file contains extra unrecognized variables (such as alternative LLM provider API keys or unrelated project variables)? Unrecognized variables are ignored by the settings schema rather than causing a startup validation failure.
- What happens when `CONFIG_DIR` uses a tilde (`~`) path in `.env` or the shell environment? Tilde expansion resolves to the user's home directory before deriving the token file path.
- What happens when a setting in `.env` is set to an empty or whitespace-only string (e.g., `MODEL=` or `ZOMATO_REDIRECT_URI=   `)? Empty or whitespace-only values are treated as unset and fall back to built-in defaults.
- What happens when `CONFIG_DIR` is not set, but `XDG_CONFIG_HOME` is set in the environment or `.env`? The configuration directory resolves to `<XDG_CONFIG_HOME>/bhookh`; otherwise it defaults to `~/.config/bhookh`.
- What happens when a secret such as `GOOGLE_API_KEY` is present in `.env` and an error occurs? Secret values are never printed or exposed in standard output, error messages, or logs.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST load all application settings through a single validated configuration model that natively reads from process environment variables and a `.env` file in the current working directory.
- **FR-002**: System MUST eliminate separate manual `.env` pre-loading and multi-step `.env` discovery fallbacks (including parent-directory traversal and custom `.env` path-override handling).
- **FR-003**: System MUST look for `.env` only in the current working directory and MUST operate normally without error when no `.env` file is present there.
- **FR-004**: System MUST continue to support all existing configuration settings using their unprefixed names: `CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, and `XDG_CONFIG_HOME` (as fallback base for `CONFIG_DIR`), along with derived `tokens_path` (`<config_dir>/tokens.json`).
- **FR-005**: System MUST enforce configuration precedence from highest to lowest: (1) explicit CLI flags, (2) process/shell environment variables, (3) `.env` file in the current working directory, and (4) built-in defaults.
- **FR-006**: System MUST treat missing, commented-out, empty, or whitespace-only values for configurable fields as unset so built-in defaults apply.
- **FR-007**: System MUST ignore unrecognized variables in `.env` or the environment so additional variables (including alternative provider API keys) do not cause validation errors.
- **FR-008**: System MUST ensure provider credentials configured in `.env` (such as `GOOGLE_API_KEY`) are available when initializing the language model without requiring manual shell exports, while never printing or logging secret values.
- **FR-009**: System MUST expand user home paths (`~`) in `CONFIG_DIR` (and `XDG_CONFIG_HOME` when used) consistently whether provided via `.env` or the shell environment.
- **FR-010**: Project documentation (`README.md`) and `.env.example` MUST accurately reflect the simplified current-working-directory `.env` loading behavior.

### Key Entities

- **Application Settings**: The single validated configuration record holding resolved runtime values (`config_dir`, `tokens_path`, `model`, `swiggy_mcp_url`, `zomato_mcp_url`, `zomato_redirect_uri`, and provider credentials as needed), populated directly from environment variables, the current working directory's `.env` file, and built-in defaults.
- **Local Environment File (`.env`)**: Optional key-value file located in the current working directory that supplies local overrides when not already defined in the shell environment.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of configuration loading flows through one unified settings model with zero separate startup `.env`-loader calls.
- **SC-002**: Running any `bhookh` command from a directory with a `.env` file resolves all documented settings and provider credentials on the first attempt with zero manual shell exports.
- **SC-003**: Running `bhookh` from a directory without a `.env` file (even when a parent directory contains one) ignores the parent file and completes with zero startup errors or warnings.
- **SC-004**: Shell environment variables and CLI flags override `.env` values 100% of the time without modifying `.env`.
- **SC-005**: All automated tests pass deterministically (100% pass rate) regardless of whether a `.env` file exists in the developer's workspace.

## Assumptions

- Simplifying `.env` fallbacks refers to removing `.env` file discovery and error-handling complexity (parent-directory searching, custom `.env` file path arguments, and custom unreadable-file fallback plumbing) in favor of standard current-working-directory `.env` loading.
- Standard `CONFIG_DIR` default resolution (`CONFIG_DIR` → `$XDG_CONFIG_HOME/bhookh` → `~/.config/bhookh`) is retained because it is standard platform convention rather than a `.env` file fallback.
- `.env` remains untracked in version control and `.env.example` remains the tracked template.
- Existing built-in default values (`google_genai:gemini-2.5-flash`, `https://mcp.swiggy.com/food`, `https://mcp-server.zomato.com/mcp`, and unset `ZOMATO_REDIRECT_URI`) remain unchanged.
