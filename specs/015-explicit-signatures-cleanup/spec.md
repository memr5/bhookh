# Feature Specification: Explicit Signatures & Fail-Fast Contract Cleanup

**Feature Branch**: `015-explicit-signatures-cleanup`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Audit cleanup and refactor of existing optional parameters, lazy default fallbacks, default-off flags, mode-multiplexing booleans, and test-only injection hooks in production code and tests to comply with Constitution v1.1.0."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Required Dependencies Passed Explicitly Inward (Priority: P1)

As a maintainer reading or changing internal components, I want every internal operation that depends on runtime settings, output consoles, token storage paths, cart-state tracking, or endpoint definitions to require those inputs explicitly instead of silently falling back to global defaults, so missing inputs fail immediately and data flow is obvious from the signature alone.

**Why this priority**: Hidden fallback chains and optional-by-default dependency parameters are the largest source of unnecessary branching and silent runtime surprises, directly violating Constitution v1.1.0 Principle II.

**Independent Test**: Verify across all internal layers (configuration, authentication, platform session handling, comparison workflow, web app, and console rendering) that invoking any internal operation without its caller-owned dependency fails immediately instead of silently reading global settings or constructing a hidden default instance, and verify all entrypoints resolve shared dependencies once and pass them inward.

**Acceptance Scenarios**:

1. **Given** an internal operation requires runtime configuration, display output, token storage location, or cart-state tracking, **When** a caller omits that input, **Then** the call fails immediately as a missing required input rather than silently substituting a global default or creating a new instance.
2. **Given** a user runs any command or starts the local web server, **When** the entrypoint initializes the workflow, **Then** runtime configuration and shared infrastructure are resolved once at the entrypoint and passed explicitly to every downstream component that needs them.
3. **Given** an internal operation receives a cart-state tracker as a required input, **When** processing platform tool responses, **Then** it operates directly on that tracker without redundant "is tracker present?" checks or an untracked fallback path.

---

### User Story 2 - Clean Production Interfaces Without Test-Only Hooks (Priority: P1)

As a maintainer or contributor, I want production interfaces to expose only parameters needed by real production callers—with zero optional parameters added solely to make automated testing convenient—so production code stays minimal and free of test-driven branches.

**Why this priority**: Test-only optional parameters threaded through multiple layers force speculative conditional branches, allow contradictory inputs in production, and violate Constitution v1.1.0 Principle V.

**Independent Test**: Inspect every production interface signature and confirm no optional parameter exists solely for automated tests; run the full automated test suite offline and confirm all tests remain deterministic and isolated from developer environment files and stored credentials.

**Acceptance Scenarios**:

1. **Given** a production workflow, query parser, platform worker, web application factory, streaming adapter, tool-override loader, or manual callback prompt, **When** inspecting its accepted inputs, **Then** no optional parameter exists solely to inject test fakes, stub builders, alternate file paths, or alternate prompt functions that production never passes.
2. **Given** automated tests need to simulate external platform calls, language model responses, authentication status checks, override files, or interactive user prompts, **When** those tests execute, **Then** they supply fakes either via already-required parameters or by substituting collaborators at real boundaries without altering production signatures.
3. **Given** a developer has a personal environment configuration file or stored credentials on disk, **When** the full automated test suite runs, **Then** every test remains deterministic, offline-safe, and completely isolated from those local files.

---

### User Story 3 - Remove Dead Flags, Unused Parameters, and Mode-Multiplexing Switches (Priority: P2)

As a maintainer, I want unused optional parameters, dead "default-off" compatibility flags for always-on production behavior, and mode-multiplexing boolean switches to be removed or split into focused operations, so every function does one clear job and invalid input combinations cannot be expressed.

**Why this priority**: Default-off flags and overloaded mode switches keep dead code paths alive, inflate conditional branching, and hide which behavior production actually uses, violating Constitution v1.1.0 Principles I and IV.

**Independent Test**: Verify that always-on production behaviors (such as platform tool overrides) execute unconditionally without opt-in flags, that no unused optional parameters remain across internal modules, and that interactive versus non-interactive authentication client construction are exposed as two separate, focused operations.

**Acceptance Scenarios**:

1. **Given** tool filtering for live platform comparisons always applies worker overrides in production, **When** tools are loaded for a platform session, **Then** worker overrides are applied by default with no opt-in "apply overrides" toggle or dead un-overridden branch.
2. **Given** authentication client construction supports both interactive browser sign-in and fail-fast non-interactive requests, **When** a caller requests an authentication client, **Then** it calls either the dedicated interactive operation (which requires a callback handler) or the dedicated non-interactive operation (which never accepts browser-launch or callback options).
3. **Given** an optional parameter on an internal helper or configuration method has no production caller varying it (such as unused timeout overrides, unused table titles, or redundant model-name defaults), **When** reviewing that signature, **Then** the unused parameter or unnecessary default is removed.

---

### User Story 4 - Preserve All End-User Behavior and Legitimate Optionality (Priority: P3)

As an end user of `bhookh` (via the command line or local web app), I want all existing commands, flags, outputs, error handling, and price comparison results to work exactly as before, while genuinely optional user and domain inputs remain optional.

**Why this priority**: This cleanup is strictly structural and governance-driven; end users must experience zero regressions and legitimate optionality must remain intact.

**Independent Test**: Run all command-line, web server, authentication, and comparison contract checks before and after the cleanup and confirm identical observable behavior, outputs, flags, and error handling.

**Acceptance Scenarios**:

1. **Given** a user invokes any existing command-line command with or without optional flags (such as address selector, model override, JSON output mode, offline status check, browser toggle, manual callback mode, custom redirect URI, fixed port, verification skip, host, or port), **When** the command runs, **Then** behavior and output match the pre-cleanup contract.
2. **Given** a user performs a comparison without specifying a delivery address hint, **When** resolving saved addresses, **Then** the system still falls back to the platform's default saved address as a genuine domain rule.
3. **Given** an internal address-fetching or local callback-listener operation has a documented domain default (such as maximum pages fetched, ephemeral port selection, or callback wait timeout), **When** called without overriding it, **Then** that genuine domain default continues to apply.

---

### Edge Cases

- What happens when an internal component is called with a missing required dependency? It fails immediately with an explicit missing-argument error instead of silently reading environment variables, local files, or creating hidden default instances.
- What happens when authentication is triggered in a non-interactive context with no valid stored session? It fails fast with an authentication-required error and cannot be accidentally configured to launch a browser or wait for a manual callback.
- What happens when interactive login runs with a custom non-loopback redirect URI? The interactive login flow keeps its existing documented manual-callback behavior without losing any command-line flag support or changing user-facing guidance.
- What happens when a single platform fails during comparison (timeout, rate limit, or expired session)? Platform fault isolation continues to degrade gracefully so the sibling platform's quote still renders cleanly.
- What happens when automated tests verify error handling for missing or malformed override files or invalid interactive input? Tests still cover every failure case by targeting real file/input boundaries rather than passing test-only override parameters into production helpers.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every internal function, method, and class MUST declare caller-owned dependencies and required inputs as required parameters without optional defaults or lazy fallback resolution inside the function body.
- **FR-002**: Global runtime configuration and shared infrastructure (such as display consoles, authentication services, and default model construction) MUST be resolved at application entrypoints (composition roots) and passed explicitly to downstream operations.
- **FR-003**: Production interfaces MUST NOT retain optional parameters or injection hooks that exist solely for automated testing (including optional fake parsers, platform fetchers, graph builders, status providers, language model instances, override file paths, or prompt callbacks not varied by production callers).
- **FR-004**: Unused optional parameters across internal operations (including parameters never passed by any caller or redundant defaults always overridden by production callers) MUST be removed.
- **FR-005**: Speculative "default-off" flags and dead fallback branches for always-on production behavior (including the worker tool-override toggle and untracked cart-interceptor mode) MUST be removed so the single production behavior executes unconditionally.
- **FR-006**: Authentication client construction MUST be split into two distinct, focused operations—interactive sign-in and non-interactive fail-fast access—eliminating the mode-multiplexing boolean flag and preventing invalid option combinations.
- **FR-007**: Mode-dependent authentication login options at the service boundary MUST preserve all existing sign-in workflows without introducing hidden defaults or contradictory option precedence.
- **FR-008**: Genuine boundary and domain optionality MUST remain optional, specifically: user-facing command-line flags, optional delivery-address hints, documented pagination limits, ephemeral callback port selection, and documented callback wait timeouts.
- **FR-009**: Redundant defensive conditionals and "is present?" checks made unreachable by making inputs required MUST be deleted so control flow reflects the stricter contracts.
- **FR-010**: Automated tests MUST be updated to pass explicit values for newly required parameters and substitute external collaborators at real boundaries, keeping tests fast, deterministic, offline-safe, and isolated from local environment and credential files.
- **FR-011**: All existing user-facing command-line commands, flags, structured outputs, web app endpoints, streaming events, authentication flows, read-only safety guarantees, secret hygiene rules, and platform fault-isolation behaviors MUST remain unchanged.
- **FR-012**: All repository quality checks (automated tests, linting, formatting, static type verification, and documentation checks) MUST pass cleanly with zero regressions after the cleanup.

### Key Entities

- **Composition Root (Entrypoint)**: The top-level command-line or local web server startup boundary where runtime configuration and shared infrastructure are resolved once and handed explicitly to internal components.
- **Internal Dependency Contract**: A required input that an internal operation needs from its caller (such as runtime settings, output console, token storage path, cart-state tracker, or endpoint configuration), with no hidden fallback.
- **Boundary / Domain Optional Input**: An input that is genuinely optional from a user or domain perspective (such as CLI flags, an optional delivery address hint, a pagination cap, an ephemeral callback port, or a documented wait timeout).
- **Test-Only Hook**: An optional parameter on a production interface whose sole purpose is substituting fakes or overrides during automated tests—prohibited in production signatures under Constitution v1.1.0.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 test-only optional parameters or dependency-injection hooks remain in any production interface signature across the codebase.
- **SC-002**: 0 internal operations fall back silently to global runtime configuration or lazily constructed default infrastructure when a caller-owned dependency is omitted.
- **SC-003**: 0 unused optional parameters, dead default-off compatibility flags, or untracked fallback paths remain in production code where production always executes a single live path.
- **SC-004**: Invalid interactive versus non-interactive authentication option combinations become unrepresentable (0 mode-multiplexing boolean flags remain on authentication client construction).
- **SC-005**: 100% of existing user-facing command-line and local web application behaviors remain unchanged, and 100% of automated tests and repository quality checks pass without regressions.
- **SC-006**: Net reduction in defensive null-checks, fallback expressions, and conditional branches directly tied to removed optional parameters across the refactored modules.

## Assumptions

- This feature is strictly a contract-hardening and simplification refactor aligned with Constitution v1.1.0; it introduces no new user-facing features or behavioral changes.
- End-user command-line flags, JSON output structures, local web API endpoints, streaming event contracts, and `.env` configuration keys are unchanged.
- Existing automated test suites are the behavioral baseline; where tests previously relied on test-only optional parameters, updating them to pass required dependencies or substitute collaborators at real boundaries preserves equivalent behavioral coverage.
- Any single-caller internal pass-through wrapper that existed only to forward optional parameters may be simplified or removed as long as external entrypoints remain intact.
- No new third-party dependencies are required.
