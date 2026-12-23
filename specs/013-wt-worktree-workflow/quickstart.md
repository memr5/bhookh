# Quickstart Validation Guide: Worktree-Based Agentic Development Workflow (`wt`)

**Feature**: `013-wt-worktree-workflow` | **Date**: 2026-12-23

## Prerequisites

- POSIX shell (`bash`), `git` (>= 2.31), `python3` (>= 3.12), and `uv`.
- Executed from a `bhookh` repository checkout or active worktree.

## End-to-End Validation Scenarios

### 1. Check Current Workspace Context

```bash
./scripts/wt status --json
```

**Expected**: Valid JSON matching `WorkspaceStatus` in [data-model.md](./data-model.md), with absolute `primary_root`, `current_root`, and `worktree_base` ending in `/.bhookh/tmp`.

### 2. Start an Isolated Worktree

```bash
./scripts/wt start demo-wt --no-sync --json
```

**Expected**:
- Valid JSON matching `StartResult` in [contracts/cli-contract.md](./contracts/cli-contract.md).
- `<WORKTREE_BASE>/demo-wt` exists on branch `demo-wt`.
- If `.env` exists in `primary_root`, `<WORKTREE_BASE>/demo-wt/.env` is a regular file (not a symlink) with `0600` permissions.
- `port` is an integer in `8001..8099`.

### 3. Verify `list` and Non-Nested Behavior

```bash
./scripts/wt list --json
```

**Expected**: JSON array containing `demo-wt` with `dirty: false`, `ahead: 0`, `behind: 0`, and excluding any worktrees outside `<WORKTREE_BASE>`.

### 4. Verify Safe Teardown Guards & Cleanup

```bash
# Uncommitted file blocks normal stop
touch "<worktree_path>/untracked.tmp"
./scripts/wt stop demo-wt   # Expect non-zero exit

# Force stop with branch deletion succeeds
./scripts/wt stop demo-wt --force --delete-branch --json
./scripts/wt prune
```

**Expected**: Normal `stop` refuses removal; `--force --delete-branch` removes the worktree and deletes branch `demo-wt`; `prune` exits `0`.

### 5. Run Automated Test Suite & Quality Gates

```bash
uv run pytest tests/unit/test_wt.py -q
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

**Expected**: All tests and static checks pass offline with zero failures.
