# Data Model: Worktree-Based Agentic Development Workflow (`wt`)

**Feature**: `013-wt-worktree-workflow` | **Date**: 2026-12-23

This feature manages git worktree state and structured CLI payloads (no database persistence). Below are the canonical entities, fields, types, and constraints.

## Entity: `Slug`

Validated identifier for a managed worktree directory under `<WORKTREE_BASE>`.

| Field | Type | Constraints |
|-------|------|-------------|
| `Slug.value` | `string` | Required; non-empty; matches `^[A-Za-z0-9][A-Za-z0-9._-]*$`; MUST NOT contain `..`, `/`, `\`, or whitespace. |

## Entity: `StartResult`

Structured output emitted by `scripts/wt start <slug> [--json]`.

| Field | Type | Constraints |
|-------|------|-------------|
| `StartResult.worktree_path` | `string` | Required; absolute filesystem path equal to `<WORKTREE_BASE>/<slug>`. |
| `StartResult.branch` | `string` | Required; non-empty local git branch name (defaults to `<slug>`, overridden by `--branch <name>`). |
| `StartResult.base` | `string` | Required; git ref from which the branch was created (defaults to `main`, overridden by `--base <ref>`). |
| `StartResult.port` | `integer` | Required; inclusive range `8001..8099`; must be an unbound TCP port on `127.0.0.1` at allocation time. |

## Entity: `StopResult`

Structured output emitted by `scripts/wt stop <slug> [--json]`.

| Field | Type | Constraints |
|-------|------|-------------|
| `StopResult.slug` | `string` | Required; validated `Slug.value`. |
| `StopResult.worktree_path` | `string` | Required; absolute filesystem path that was removed. |
| `StopResult.branch` | `string \| null` | Local branch name associated with the worktree, or `null` if detached HEAD. |
| `StopResult.removed` | `boolean` | Required; `true` when worktree removal succeeded. |
| `StopResult.branch_deleted` | `boolean` | Required; `true` only when `--delete-branch` was passed and the local branch was deleted. |

## Entity: `WorktreeEntry`

Element of the array emitted by `scripts/wt list [--json]`. Only worktrees whose absolute path resides directly under `<WORKTREE_BASE>/` are included.

| Field | Type | Constraints |
|-------|------|-------------|
| `WorktreeEntry.slug` | `string` | Required; basename of `worktree_path`. |
| `WorktreeEntry.worktree_path` | `string` | Required; absolute filesystem path under `<WORKTREE_BASE>/`. |
| `WorktreeEntry.branch` | `string \| null` | Local branch name (without `refs/heads/` prefix), or `null` if detached HEAD. |
| `WorktreeEntry.dirty` | `boolean` | Required; `true` if `git status --porcelain` is non-empty, `false` if clean. |
| `WorktreeEntry.ahead` | `integer` | Required; `>= 0`; count of commits in worktree `HEAD` not reachable from `main`. |
| `WorktreeEntry.behind` | `integer` | Required; `>= 0`; count of commits in `main` not reachable from worktree `HEAD`. |

## Entity: `WorkspaceStatus`

Structured output emitted by `scripts/wt status [--json]`.

| Field | Type | Constraints |
|-------|------|-------------|
| `WorkspaceStatus.is_worktree` | `boolean` | Required; `true` when `current_root != primary_root`, `false` when in the primary repository. |
| `WorkspaceStatus.primary_root` | `string` | Required; absolute filesystem path to the primary repository root (`dirname` of `--git-common-dir`). |
| `WorkspaceStatus.current_root` | `string` | Required; absolute filesystem path to the active checkout top-level directory (`--show-toplevel`). |
| `WorkspaceStatus.worktree_base` | `string` | Required; absolute filesystem path equal to `<dirname(primary_root)>/.bhookh/tmp`. |
| `WorkspaceStatus.branch` | `string \| null` | Current local branch name, or `null` if detached HEAD. |

## State Transitions (Managed Worktree Lifecycle)

1. **Absent** -> `wt start <slug>` -> **Active (Clean)**
   - Creates `<WORKTREE_BASE>/<slug>` and branch `<branch>` from `<base>`.
   - Copies `.env` with `0600` permissions if present in `primary_root`.
   - Runs `uv sync --all-extras --frozen` unless `--no-sync`.
   - Runs `uv run pytest -q` only if `--verify`.
2. **Active (Clean)** <-> developer edits/commits <-> **Active (Dirty / Unmerged)**
3. **Active (Clean & Merged)** -> `wt stop <slug>` -> **Removed** (branch kept unless `--delete-branch`).
4. **Active (Dirty or Unmerged)** -> `wt stop <slug>` -> **Refused (non-zero exit)**; requires `--force` to transition to **Removed**.
5. **Stale Metadata / Orphaned Empty Dir** -> `wt prune` -> **Cleaned**.
