# Feature Specification: Worktree-Based Agentic Development Workflow (`wt`)

**Feature Branch**: `wt-worktree-workflow`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Create a worktree-based agentic development workflow (`wt`) for bhookh with isolated workspace lifecycle management (`start`, `stop`, `list`, `status`, `prune`), dynamic worktree base path resolution relative to the primary repository root, secret-safe `.env` copying, free port allocation for parallel local servers, always-on root agent policy (`AGENTS.md`) enforcing human-in-the-loop completion and quality gates, and fast offline automated tests."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start an Isolated Development Workspace (Priority: P1)

A developer or AI coding agent needs to begin work on a new feature or bugfix without touching or risking uncommitted work in the primary repository checkout. They invoke the `start` command with a concise task identifier (`<slug>`), receive a ready-to-use isolated workspace directory on a dedicated branch with its own environment and an available local server port, and immediately begin work inside that absolute path.

**Why this priority**: Starting an isolated workspace is the core capability of the workflow. Without it, neither parallel development nor safe agentic isolation from `main` is possible.

**Independent Test**: Can be fully tested by invoking `start <slug>` from both the primary repository and from inside an existing worktree, verifying that a sibling isolated workspace is created on the expected branch, local `.env` is copied with owner-only permissions when present, dependencies are synchronized unless skipped, an unused port in `8001–8099` is reported, and both human-readable and structured machine-readable outputs contain the absolute workspace path, branch, base reference, and port.

**Acceptance Scenarios**:

1. **Given** a clean or dirty primary repository on `main`, **When** a user runs `start my-feature --json`, **Then** a new isolated workspace is created at `<WORKTREE_BASE>/my-feature` on branch `my-feature` branched from `main`, its environment is synchronized, an available port in `8001–8099` is selected, and valid JSON is emitted containing absolute `worktree_path`, `branch`, `base`, and `port` without modifying the primary checkout.
2. **Given** a `.env` file exists in the primary repository root, **When** a user runs `start my-feature`, **Then** `.env` is copied (never symlinked) into the new workspace with owner-only read/write permissions (`0600`) so changes or secrets remain isolated and protected.
3. **Given** a user wants a custom starting reference, custom branch name, fast skip of environment sync, or optional pre-work test verification, **When** they pass `--base <ref>`, `--branch <name>`, `--no-sync`, or `--verify`, **Then** the command honors each option, skipping test execution by default unless `--verify` is explicitly requested.
4. **Given** a user invokes `start another-feature` from inside an already-active worktree, **When** the command resolves the managed workspace base path, **Then** the new workspace is created as a sibling under the same `<WORKTREE_BASE>` (never nested inside the current worktree).
5. **Given** an invalid slug (empty, containing path traversal such as `..`, slashes, whitespace, or disallowed characters), or an existing workspace/branch collision, **When** a user runs `start <slug>`, **Then** the command fails fast with a clear diagnostic message and non-zero exit status without leaving partial directories behind.

---

### User Story 2 - Inspect Workspace Context and List Active Workspaces (Priority: P2)

Before starting a task or when juggling multiple parallel agent sessions, a developer or agent needs to check whether they are currently inside the primary repository or an isolated worktree (`status`) and view all active managed workspaces with their branch, cleanliness, and divergence from `main` (`list`).

**Why this priority**: Agents must check their current workspace context before creating a new workspace to avoid nested worktrees, and developers need visibility into all active parallel workspaces to review or clean them up.

**Independent Test**: Can be fully tested by running `status` and `list` (in both human-readable and `--json` modes) from the primary repository and from inside a managed worktree with clean, dirty, ahead, and behind states, verifying all reported paths are absolute and statuses match repository state.

**Acceptance Scenarios**:

1. **Given** the user is in the primary repository, **When** they run `status --json`, **Then** the output reports `is_worktree: false`, absolute `primary_root`, absolute `current_root` (equal to `primary_root`), absolute `worktree_base`, and the current `branch`.
2. **Given** the user is inside a managed worktree, **When** they run `status --json`, **Then** the output reports `is_worktree: true`, absolute `primary_root` pointing to the main repository, absolute `current_root` pointing to the active worktree, the same absolute `worktree_base`, and the worktree's current `branch`.
3. **Given** multiple active worktrees exist under `<WORKTREE_BASE>` (e.g., one clean and ahead of `main`, one with uncommitted modifications) plus unrelated worktrees outside `<WORKTREE_BASE>`, **When** the user runs `list --json`, **Then** only worktrees under `<WORKTREE_BASE>` are listed, each with its absolute path, branch name, clean/dirty status, and ahead/behind commit counts relative to `main`.
4. **Given** no managed worktrees exist under `<WORKTREE_BASE>`, **When** the user runs `list` or `list --json`, **Then** it succeeds cleanly, showing an informative empty state (or an empty JSON list `[]`).

---

### User Story 3 - Safely Stop and Prune Managed Workspaces (Priority: P2)

After a developer has reviewed and merged a feature branch (or decided to abandon an experiment), they need a safe way to remove the isolated workspace (`stop`) without accidentally losing uncommitted edits or unmerged commits, plus a housekeeping command (`prune`) to clear stale metadata and orphaned empty directories.

**Why this priority**: Safe teardown prevents accidental data loss during human-in-the-loop completion while keeping disk and git metadata tidy across many agent sessions.

**Independent Test**: Can be fully tested by attempting to `stop` workspaces that are clean/merged, dirty (modified or untracked files), or have unmerged commits—with and without `--force` and `--delete-branch`—and running `prune` when stale metadata and orphaned empty directories exist.

**Acceptance Scenarios**:

1. **Given** a managed workspace with uncommitted changes, untracked files, or commits not yet merged into `main`, **When** the user runs `stop <slug>` without `--force`, **Then** removal is refused with a clear explanation and non-zero exit status, leaving the workspace and branch intact.
2. **Given** a clean managed workspace whose commits are merged (or when `--force` is explicitly provided), **When** the user runs `stop <slug>`, **Then** the workspace directory is removed, stale worktree metadata is pruned, and the local branch is preserved unless `--delete-branch` is also passed.
3. **Given** `--delete-branch` is passed to `stop <slug>`, **When** the workspace is removed, **Then** the local branch is deleted safely (requiring merge unless `--force` is also passed, in which case force deletion is performed).
4. **Given** stale worktree administrative entries or orphaned empty directories exist under `<WORKTREE_BASE>`, **When** the user runs `prune`, **Then** stale metadata is pruned and orphaned empty directories under `<WORKTREE_BASE>` are removed without touching active worktrees or non-empty directories.

---

### User Story 4 - Always-On Agent Policy Enforcement (Priority: P3)

Any AI coding agent opening the repository automatically receives clear, enforceable workspace isolation and human-in-the-loop governance rules via a root policy document (`AGENTS.md`), ensuring every feature or bugfix is developed in an isolated worktree, verified against project quality gates, and handed off to the human reviewer without unauthorized merges, pushes, or workspace deletion.

**Why this priority**: The workflow tool alone does not guarantee agents will use it consistently; an always-on root policy closes the behavioral loop so every agent session follows the same safe protocol automatically.

**Independent Test**: Can be verified by inspecting the root `AGENTS.md` against all required policy clauses: status-first check, worktree-only development via `start`, absolute path discipline, no in-worktree branch switching, assigned port usage, explicit prohibition on auto-merge/auto-push/auto-stop, quality gate commands, and reference to the project constitution.

**Acceptance Scenarios**:

1. **Given** an AI coding agent starts a new task in the repository, **When** it reads the root `AGENTS.md`, **Then** it has unambiguous instructions to run `status --json` first, create a sibling worktree via `start <slug> --json` if not already in one, and perform all edits and commands inside the returned absolute `worktree_path`.
2. **Given** an agent finishes implementing a task inside a worktree, **When** it follows `AGENTS.md`, **Then** it runs all required quality gates, commits its work on the feature branch, reports the branch name and absolute `worktree_path` to the user, and stops without merging, pushing, or running `stop` until explicitly instructed by the user.

---

### Edge Cases

- **Missing `.env` in primary repo**: `start` succeeds cleanly without creating an empty `.env` or failing.
- **Unrelated worktrees outside `<WORKTREE_BASE>`**: Existing worktrees located outside `<WORKTREE_BASE>` (e.g., sibling directories managed manually) are never listed by `list`, never modified by `stop`, and never touched by `prune`.
- **Invalid or missing `<slug>`**: Empty slug, slugs starting with `-` or `.`, or slugs containing `/`, `\`, `..`, or whitespace are rejected immediately with a non-zero exit code.
- **Port exhaustion in `8001–8099`**: If every port in `8001–8099` is currently bound on localhost, `start` fails fast with an explicit error rather than silently assigning an occupied port.
- **Stopping a non-existent slug**: `stop <unknown-slug>` fails fast with a clear error message and non-zero exit status.
- **Stopping the worktree from inside itself**: If a user attempts to `stop` the worktree they are currently standing in, the command refuses or handles it safely without corrupting repository state.
- **Detached HEAD in primary repo or worktree**: `status` and `list` handle detached HEAD gracefully (reporting a clear detached state instead of crashing).
- **Non-empty orphaned directory under `<WORKTREE_BASE>`**: `prune` removes only empty orphaned directories under `<WORKTREE_BASE>` and leaves non-empty directories untouched so untracked user files are never silently destroyed.
- **Machine portability**: Moving or cloning the repository to any directory path on any developer machine produces the exact same relative sibling structure (`<parent-of-primary-root>/.bhookh/tmp`) with zero hardcoded machine paths.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST provide an executable workflow command at `scripts/wt` that resolves the primary repository root and managed worktree base directory dynamically (`<parent-of-primary-root>/.bhookh/tmp`) with zero hardcoded machine paths, producing identical paths whether invoked from the primary repository or from inside any worktree.
- **FR-002**: `start <slug>` MUST validate `<slug>` against a safe identifier pattern (rejecting empty values, leading dashes/dots, path separators, traversal sequences, and whitespace) before creating any directory or branch.
- **FR-003**: `start <slug>` MUST create an isolated worktree at `<WORKTREE_BASE>/<slug>` on local branch `<slug>` by default (or `<name>` when `--branch <name>` is given), branched from `main` by default (or `<ref>` when `--base <ref>` is given).
- **FR-004**: When a `.env` file exists in the primary repository root, `start <slug>` MUST copy it (never symlink it) into the new worktree with owner-only `0600` permissions; when `.env` does not exist, `start` MUST proceed without error.
- **FR-005**: `start <slug>` MUST synchronize the project environment in the new worktree by default and skip synchronization when `--no-sync` is passed.
- **FR-006**: `start <slug>` MUST select an available local TCP port in the inclusive range `8001–8099` for running the local server and fail fast if no port in that range is available.
- **FR-007**: `start <slug>` MUST skip running the test suite by default to remain fast, and MUST run the test suite inside the new worktree only when `--verify` is passed (failing if tests fail).
- **FR-008**: `start <slug>` MUST output the absolute `worktree_path`, `branch`, `base`, and `port` in human-readable form by default, or as valid JSON when `--json` is passed.
- **FR-009**: `stop <slug>` MUST refuse to remove a worktree if it contains uncommitted changes, untracked files, or commits not merged into `main`, unless `--force` is explicitly passed.
- **FR-010**: When safety checks pass (or `--force` is passed), `stop <slug>` MUST remove the worktree, prune stale worktree metadata, and leave the local branch intact unless `--delete-branch` is explicitly passed.
- **FR-011**: When `--delete-branch` is passed to `stop <slug>`, the system MUST delete the worktree's local branch using safe deletion by default, or force deletion when `--force` is also passed.
- **FR-012**: `stop <slug>` MUST support `--json` structured output reporting the removed workspace details and whether the branch was deleted.
- **FR-013**: `list` MUST enumerate only active worktrees located under `<WORKTREE_BASE>`, reporting each worktree's absolute path, branch, clean/dirty status, and ahead/behind commit counts relative to `main`, in human-readable format by default or as a JSON array with `--json`.
- **FR-014**: `status` MUST report `is_worktree` (boolean), absolute `primary_root`, absolute `current_root`, absolute `worktree_base`, and current `branch`, in human-readable format by default or as a JSON object with `--json`.
- **FR-015**: `prune` MUST prune stale git worktree metadata and remove orphaned empty directories under `<WORKTREE_BASE>` without affecting active worktrees, non-empty directories, or worktrees outside `<WORKTREE_BASE>`.
- **FR-016**: The repository MUST include a root `AGENTS.md` policy file (without creating a separate skill) that mandates: checking `status --json` first to avoid nested worktrees; developing features/bugfixes in isolated worktrees via `start <slug> --json` rather than directly on `main`; operating inside the returned absolute `worktree_path`; never switching branches in-place inside a worktree; using the assigned port for the local server; strict human-in-the-loop completion (never auto-merging, auto-pushing, or running `stop` without explicit user approval); committing on the feature branch and reporting branch + absolute `worktree_path`; and referencing `.specify/memory/constitution.md` and all repository quality gates.
- **FR-017**: The system MUST introduce zero new third-party runtime or development dependencies.
- **FR-018**: All subcommands MUST be verified by fast, deterministic, offline automated tests that run against isolated temporary repositories without touching the developer's primary checkout, `.env`, or external network.

### Key Entities

- **Managed Worktree**: An isolated checkout located at `<WORKTREE_BASE>/<slug>`, associated with a slug, absolute path, local branch name, base reference, clean/dirty working tree state, and ahead/behind counts relative to `main`.
- **Workspace Context (`status`)**: The resolved environment view for the current working directory, consisting of `is_worktree`, `primary_root`, `current_root`, `worktree_base`, and `branch`.
- **Start Result**: The structured handoff payload produced by `start`, consisting of `worktree_path` (absolute), `branch`, `base`, and `port` (`8001–8099`).
- **Agent Policy (`AGENTS.md`)**: The always-on repository-level governance document defining mandatory worktree usage, quality gates, and human-in-the-loop boundaries for coding agents.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Starting a new isolated workspace with `--no-sync` completes in under 2 seconds in automated tests, and starting with full environment sync completes cleanly without modifying any file in the primary checkout (0 unintended changes in `git status` of the primary repo).
- **SC-002**: 100% of `start`, `stop`, `list`, and `status` invocations with `--json` emit syntactically valid JSON containing all required fields and absolute filesystem paths.
- **SC-003**: 100% of unsafe teardown attempts (dirty working tree, untracked files, or unmerged commits without `--force`) are blocked with a non-zero exit code and zero data loss.
- **SC-004**: Invoking any subcommand from the primary repository or from inside an active worktree resolves the exact same `primary_root` and `worktree_base` in 100% of cases, preventing nested worktrees.
- **SC-005**: The automated test suite for the workflow passes completely offline in under 10 seconds with zero modifications to the host repository or developer environment.
- **SC-006**: Every required rule in `AGENTS.md` (worktree isolation, status-first check, absolute path usage, port usage, human-in-the-loop prohibition on auto-merge/push/stop, constitution reference, and all five quality gate commands) is present and verifiable.

## Assumptions

- Developers and agents run in a POSIX-compatible environment (Linux/macOS) with `bash`, `git` (supporting `--path-format=absolute` on `git rev-parse`, available since Git 2.31), `python3`, and `uv` already installed.
- The primary repository's default integration branch is `main`, while custom bases remain supported via `--base <ref>`.
- No separate `.agents/skills/` entry is needed because root `AGENTS.md` serves as the always-on agent policy.
- Worktrees created outside `<WORKTREE_BASE>` (e.g., pre-existing manual worktrees) are out of scope for management by `list`, `stop`, and `prune` and must remain untouched.
