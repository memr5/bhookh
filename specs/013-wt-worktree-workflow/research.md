# Research: Worktree-Based Agentic Development Workflow (`wt`)

**Feature**: `013-wt-worktree-workflow` | **Date**: 2026-12-23

## Decision 1: Implementation Language & Dependency Footprint

- **Decision**: Implement `scripts/wt` as a standalone executable Bash script (`#!/usr/bin/env bash`, `set -euo pipefail`) using standard POSIX/Git utilities and the existing `python3` interpreter for JSON formatting and TCP port probing.
- **Rationale**:
  - Satisfies the zero-new-dependency requirement (Constitution Technical Constraints & Principle I).
  - Works even before `uv sync` has been run in a fresh checkout or worktree, because it does not depend on the project's `.venv` being bootstrapped first.
  - Using `python3` (already required at 3.12+ by `bhookh`) for JSON serialization avoids fragile string interpolation and avoids requiring `jq`, while `socket.bind(("127.0.0.1", port))` provides portable TCP port probing on both Linux and macOS without relying on platform-specific `ss`/`lsof`/`netstat` flags.
- **Alternatives considered**:
  - *Typer subcommand inside `src/bhookh/cli/`*: Rejected because invoking `wt` before `.venv` exists or across worktrees couples workspace bootstrapping to the Python package being edited.
  - *Pure Bash JSON + `ss`/`lsof`*: Rejected because manual JSON string escaping is error-prone and `ss`/`lsof` availability differs across Linux/macOS environments.

## Decision 2: Dynamic Primary Root and Worktree Base Resolution

- **Decision**: Resolve repository paths using:
  ```bash
  GIT_COMMON_DIR="$(git rev-parse --path-format=absolute --git-common-dir)"
  PRIMARY_ROOT="$(dirname "$GIT_COMMON_DIR")"
  CURRENT_ROOT="$(git rev-parse --path-format=absolute --show-toplevel)"
  WORKTREE_BASE="$(dirname "$PRIMARY_ROOT")/.bhookh/tmp"
  ```
- **Rationale**:
  - `git rev-parse --path-format=absolute --git-common-dir` (available since Git 2.31; environment has Git 2.43.0) always resolves to `<primary-root>/.git` regardless of whether the command is executed from the primary repository, a subdirectory of the primary repository, or any linked worktree.
  - Deriving `PRIMARY_ROOT` via `dirname` and `WORKTREE_BASE` via `$(dirname "$PRIMARY_ROOT")/.bhookh/tmp` guarantees zero hardcoded machine paths and identical resolution from any worktree, preventing nested worktrees.
  - `is_worktree` is deterministically `true` when `CURRENT_ROOT != PRIMARY_ROOT` and `false` otherwise.
- **Alternatives considered**:
  - *Hardcoded workspace base path*: Rejected — breaks portability across developer machines and CI/test `tmp_path` repositories.
  - *Storing worktrees inside `.worktrees/` within the primary repo*: Rejected — risks polluting IDE watchers, grep/test discovery, or accidental `git add` in the primary checkout.

## Decision 3: Secret-Safe `.env` Propagation

- **Decision**: When `"$PRIMARY_ROOT/.env"` exists, copy it as a regular file (`cp "$PRIMARY_ROOT/.env" "$WORKTREE_PATH/.env"`) and enforce `chmod 600 "$WORKTREE_PATH/.env"`. Never symlink `.env`.
- **Rationale**:
  - Aligns with Constitution Principle III (Strict Read-Only Safety & Secret Hygiene): owner-only `0600` permissions protect API keys and secrets, while copying instead of symlinking ensures edits in one worktree cannot mutate another worktree's or the primary repo's `.env`.
  - When `.env` is absent in the primary repo (such as in CI or automated tests), `start` succeeds silently without creating an empty file.
- **Alternatives considered**:
  - *Symlinking `.env`*: Rejected — mutating `.env` in a worktree would silently affect the primary checkout and sibling worktrees.

## Decision 4: Safe Teardown Guards in `stop`

- **Decision**: Before removing `<WORKTREE_BASE>/<slug>`, unless `--force` is specified, `stop` verifies:
  1. The caller's current root is not the target worktree being removed.
  2. `git -C "$WORKTREE_PATH" status --porcelain` is empty (no staged, unstaged, or untracked files).
  3. `git -C "$PRIMARY_ROOT" merge-base --is-ancestor "$WORKTREE_HEAD" main` succeeds (no unmerged commits relative to `main`).
  Branch deletion occurs only when `--delete-branch` is explicitly passed (`git branch -d`, or `git branch -D` when `--force` is also set).
- **Rationale**:
  - Enforces fail-fast safety (Constitution Principle II) and prevents accidental loss of unreviewed work.
  - Keeps branch lifecycle explicit so users can remove a worktree while retaining the branch for later inspection unless they opt into `--delete-branch`.
- **Alternatives considered**:
  - *Always deleting branches on `stop`*: Rejected — violates least-astonishment and risks deleting branches still under review.

## Decision 5: Always-On Root `AGENTS.md` (No Separate Skill)

- **Decision**: Place the agent workflow policy in a single root `AGENTS.md` file rather than a separate `.agents/skills/` skill.
- **Rationale**:
  - Coding agents automatically load root `AGENTS.md` on every session without needing explicit skill discovery or activation, guaranteeing consistent worktree isolation, quality gate compliance, and human-in-the-loop boundaries.
  - Keeps governance simple with a single source of truth (Constitution Principles I & II).
- **Alternatives considered**:
  - *Creating a `.agents/skills/wt/SKILL.md` skill*: Rejected per user decision — skills are opt-in/on-demand, whereas worktree isolation must be always-on.
