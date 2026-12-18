# Feature Specification: Dotenv Configuration Management

**Feature Branch**: `002-dotenv-config`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "I want env vars being used in the project be controlled by a .env file - First list down all of these constants"

## Clarifications

### Session 2026-12-18

- Scope: Only Project and External/System environment variables are controlled via `.env`; internal hardcoded constants remain out of scope.
- Naming: Project environment variables drop the `BHOOKH_` prefix (`CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`).
- Q: Should the previous `BHOOKH_*` environment variable names be removed completely or kept as a fallback alongside the new unprefixed names? → A: Clean break — remove all `BHOOKH_*` names completely and recognize only the unprefixed names (`CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`).

## Configuration Constants Inventory

The following environment variables and default configuration constants are currently used in the project and fall under `.env` file management:

### Project Environment Variables

| Variable | Current Default | Purpose |
| :--- | :--- | :--- |
| `CONFIG_DIR` *(formerly `BHOOKH_CONFIG_DIR`)* | `$XDG_CONFIG_HOME/bhookh` or `~/.config/bhookh` | Directory storing local configuration and OAuth tokens (`tokens.json`) |
| `MODEL` *(formerly `BHOOKH_MODEL`)* | `google_genai:gemini-2.5-flash` | Language model identifier used for price comparisons and chat |
| `SWIGGY_MCP_URL` *(formerly `BHOOKH_SWIGGY_MCP_URL`)* | `https://mcp.swiggy.com/food` | Swiggy Food service endpoint URL |
| `ZOMATO_MCP_URL` *(formerly `BHOOKH_ZOMATO_MCP_URL`)* | `https://mcp-server.zomato.com/mcp` | Zomato service endpoint URL |
| `ZOMATO_REDIRECT_URI` *(formerly `BHOOKH_ZOMATO_REDIRECT_URI`)* | *(unset; uses local loopback callback)* | Optional whitelisted OAuth redirect URI override for Zomato |

### External / System Environment Variables Used by the Project

| Variable | Current Default | Purpose |
| :--- | :--- | :--- |
| `GOOGLE_API_KEY` | *(required for default Gemini model)* | API key for the default language model provider (or the corresponding key for another selected provider, such as `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`) |
| `XDG_CONFIG_HOME` | *(system default `~/.config`)* | Fallback base directory used when `CONFIG_DIR` is not set |

### Related Internal Constants (Not Currently Environment-Controlled)

For completeness, the following constants are currently hardcoded and remain internal defaults unless explicitly promoted to environment variables in a future change:
- `DEFAULT_MCP_SCOPES` (`"mcp:tools"`)
- `SWIGGY_LOGOUT_URL` (`"https://mcp.swiggy.com/auth/logout"`)
- `CALLBACK_HOST` (`"127.0.0.1"`) and `CALLBACK_PATH` (`"/callback"`)
- Default non-interactive OAuth redirect URI (`"http://127.0.0.1:8765/callback"`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Automatic Loading of `.env` Settings on Every Command (Priority: P1)

As a user running any `bhookh` command (`auth`, `compare`, or `chat`), I want the application to automatically read my project `.env` file at startup so I do not have to manually `export` environment variables like `GOOGLE_API_KEY`, `MODEL`, or `CONFIG_DIR` in every new terminal session.

**Why this priority**: This is the core user value of the feature—eliminating repetitive manual environment exports and ensuring all project settings (both project-specific and model provider credentials) work out of the box from a single local `.env` file.

**Independent Test**: Place valid values for `MODEL`, `CONFIG_DIR`, and `GOOGLE_API_KEY` in a `.env` file with none of those variables exported in the shell, run a `bhookh` command, and verify that all values are loaded and applied.

**Acceptance Scenarios**:

1. **Given** a `.env` file in the working directory defining `CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, and `GOOGLE_API_KEY`, **When** the user runs any `bhookh` command in a clean shell without exported variables, **Then** the application resolves all settings and provider credentials from the `.env` file.
2. **Given** no `.env` file exists in the working directory or parent directories, **When** the user runs a `bhookh` command, **Then** the application starts normally using existing shell environment variables and built-in defaults without error.
3. **Given** a `.env` file where optional keys are left empty (e.g., `ZOMATO_REDIRECT_URI=`) or commented out, **When** the user runs a `bhookh` command, **Then** the application falls back to its built-in defaults for those keys.

---

### User Story 2 - Predictable Precedence Across CLI Flags, Shell Environment, `.env`, and Defaults (Priority: P1)

As a user or developer running one-off overrides or automated tests, I want explicit command-line flags and shell-exported environment variables to override values in `.env`, while `.env` overrides built-in defaults, so temporary overrides never require editing `.env`.

**Why this priority**: Without clear precedence rules, users cannot run quick one-off model overrides (e.g., `MODEL=... bhookh compare ...` or `--model ...`) and automated tests could accidentally pick up a developer's local `.env` secrets.

**Independent Test**: Define `MODEL` in `.env`, run a command with a different `MODEL` set in the shell environment (and separately with the `--model` flag), and verify the higher-precedence value wins in each case.

**Acceptance Scenarios**:

1. **Given** `MODEL` is set to Model A in `.env` and set to Model B in the shell environment, **When** the user runs a `bhookh` command, **Then** Model B is used.
2. **Given** `MODEL` is set in `.env` and/or the shell environment, **When** the user passes `--model` on the command line, **Then** the command-line flag value is used.
3. **Given** a variable is unset in the shell and set in `.env`, **When** the user runs a `bhookh` command, **Then** the `.env` value overrides the built-in default.

---

### User Story 3 - Ready-to-Use `.env.example` Template and Safe Secret Hygiene (Priority: P2)

As a user setting up `bhookh` for the first time, I want a tracked `.env.example` template listing every supported environment variable with its default value and a brief comment so I can copy it to `.env` and configure the project in seconds without accidentally committing secrets.

**Why this priority**: A self-documenting template makes all supported constants discoverable and reduces onboarding friction, while ensuring real credentials stay out of version control.

**Independent Test**: Copy `.env.example` to `.env`, inspect that every documented variable from the inventory is present with clear comments and safe placeholder/default values, and verify that `.env` remains ignored by version control while `.env.example` is tracked.

**Acceptance Scenarios**:

1. **Given** a fresh clone of the repository, **When** the user inspects `.env.example`, **Then** every supported environment variable (`CONFIG_DIR`, `MODEL`, `GOOGLE_API_KEY`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, `XDG_CONFIG_HOME`) is listed with its default or placeholder and a concise explanation.
2. **Given** the user copies `.env.example` to `.env` and fills in their `GOOGLE_API_KEY`, **When** they check version control status, **Then** `.env` is ignored and never staged as an untracked secret.

---

### Edge Cases

- What happens when `.env` contains leading/trailing whitespace, quoted values, or inline comments? Values are parsed consistently according to standard `.env` syntax and trimmed before use so whitespace-only values fall back to defaults.
- What happens when `.env` contains malformed lines or is unreadable due to file permissions? The application fails or warns clearly without leaking secret values from other lines.
- What happens when `bhookh` is invoked from a subdirectory inside the project? The application locates the project's `.env` file reliably (or clearly documents lookup from the current working directory up to the project root).
- What happens when `CONFIG_DIR` in `.env` uses `~` (tilde) or a relative path? Tilde expansion continues to work identically to shell-exported values.
- What happens when automated tests run in a workspace that has a local `.env` file? Tests remain isolated and deterministic, not accidentally polluted by a developer's personal `.env`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST automatically load environment variables from a `.env` file at CLI startup before resolving configuration settings or initializing external model providers.
- **FR-002**: System MUST support controlling all documented project and external/system environment variables via `.env`, recognizing only the unprefixed project variable names (`CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`) along with `GOOGLE_API_KEY` (and any alternative provider API keys) and `XDG_CONFIG_HOME`; legacy `BHOOKH_*` names MUST be removed with no fallback.
- **FR-003**: System MUST enforce the following configuration precedence from highest to lowest: (1) explicit CLI flags, (2) already-set shell/process environment variables, (3) `.env` file values, and (4) built-in defaults.
- **FR-004**: System MUST treat missing, commented-out, empty, or whitespace-only values in `.env` as unset so that built-in defaults apply seamlessly.
- **FR-005**: System MUST operate normally without error when no `.env` file is present.
- **FR-006**: System MUST expose `.env`-loaded provider credentials (such as `GOOGLE_API_KEY`) to downstream model provider clients without requiring separate manual `export` commands.
- **FR-007**: Repository MUST include a version-controlled `.env.example` file documenting every supported environment variable, its default value (or placeholder), and its purpose.
- **FR-008**: Repository MUST keep `.env` excluded from version control so user secrets are never accidentally committed.
- **FR-009**: Project documentation (`README.md`) MUST explain how to create and use `.env` from `.env.example` alongside the environment variables reference table.
- **FR-010**: System MUST never print or log secret values loaded from `.env` (such as `GOOGLE_API_KEY`) in normal output or error messages.

### Key Entities

- **Environment File (`.env`)**: Local, untracked key-value configuration file holding user-specific runtime overrides and API credentials.
- **Environment Template (`.env.example`)**: Tracked reference file enumerating all supported configuration variables, their defaults, and usage descriptions.
- **Runtime Settings**: The resolved set of configuration values (`config_dir`, `tokens_path`, `model`, `swiggy_mcp_url`, `zomato_mcp_url`, `zomato_redirect_uri`) assembled after applying precedence rules across CLI flags, shell environment, `.env`, and built-in defaults.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user can configure and run any `bhookh` command using only a `.env` file (zero `export` commands in the shell) on the first attempt.
- **SC-002**: 100% of the documented environment variables in the project inventory are configurable via `.env` and documented in `.env.example`.
- **SC-003**: Overriding any `.env` variable via a shell environment variable or CLI flag succeeds 100% of the time without modifying `.env`.
- **SC-004**: Running `bhookh` in an environment with no `.env` file produces zero startup errors or warnings and preserves all existing default behaviors.
- **SC-005**: Existing and new automated tests run deterministically with 100% pass rate regardless of whether a developer has a local `.env` file present in the workspace.

## Assumptions

- Shell/process environment variables take precedence over `.env` values (non-overriding load), which is the industry standard for local CLI tools and ensures CI/test environments and one-off shell overrides work as expected.
- Only the project and external/system environment variables currently used by the project (`CONFIG_DIR`, `MODEL`, `SWIGGY_MCP_URL`, `ZOMATO_MCP_URL`, `ZOMATO_REDIRECT_URI`, `XDG_CONFIG_HOME`, and LLM provider API keys such as `GOOGLE_API_KEY`) are in scope; legacy `BHOOKH_*` names are removed completely (clean break), and internal protocol/safety constants (`DEFAULT_MCP_SCOPES`, `SWIGGY_LOGOUT_URL`, `CALLBACK_HOST`, `CALLBACK_PATH`, and non-interactive fallback redirect URI) remain hardcoded.
- `.env` is discovered relative to the current working directory (walking upward to locate the project `.env` if invoked from a subdirectory) and is loaded once at entry before settings or provider clients are initialized.
- `.env` is already listed in `.gitignore` and will remain untracked.
