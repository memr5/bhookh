# Agent Development Policy (`bhookh`)

This repository uses an isolated git worktree workflow (`scripts/wt`) and enforces human-in-the-loop completion. Every coding agent operating in this repository MUST follow these rules automatically.

## 1. Worktree-First Development (Mandatory)

1. **Always check workspace context first** to avoid creating nested worktrees:
   ```bash
   ./scripts/wt status --json
   ```
2. **Never implement features or bugfixes directly on `main`** in the primary checkout.
3. If `is_worktree` is `false`, **start an isolated sibling worktree** before making any edits:
   ```bash
   ./scripts/wt start <slug> --json
   ```
   This creates a sibling workspace under `<WORKTREE_BASE>/<slug>`, copies `.env` (if present) with `0600` permissions, synchronizes the environment, and allocates an available local server port in `8001–8099`.

## 2. In-Worktree Discipline

- **Operate strictly inside the returned absolute `worktree_path`**: all file reads/edits, git operations, test runs, and commands MUST target the absolute `worktree_path`.
- **Never switch branches in place** inside a worktree: do NOT run `git checkout` or `git switch` to move a worktree onto another branch. Start a separate worktree for a separate task.
- **Use the assigned port** whenever starting the local server:
  ```bash
  bhookh serve --port <port>
  ```
- Inspect active managed worktrees with `./scripts/wt list --json`.

## 3. Human-in-the-Loop Completion (NON-NEGOTIABLE)

- **NEVER** auto-merge branches into `main`.
- **NEVER** auto-push branches or tags to any remote.
- **NEVER** run `./scripts/wt stop <slug>` or delete a worktree without explicit user instruction.
- When your task is complete:
  1. Ensure all quality gates below pass inside the worktree.
  2. Run the **`code-reviewer`** pre-commit review workflow (Section 5) and stamp the staged diff before committing.
  3. Commit your changes cleanly on the feature branch (do NOT bypass pre-commit hooks).
  4. Report the **branch name**, **commit SHA**, and **absolute `worktree_path`** to the user and stop for human review.

## 4. Constitution & Quality Gates

All changes MUST comply with [`.specify/memory/constitution.md`](.specify/memory/constitution.md) (Simplicity First, Explicit Over Implicit, Strict Read-Only Safety & Secret Hygiene, Clean Layering, Red–Green–Refactor TDD, and Static Code Quality).

Before committing or reporting completion, run and pass all five quality gates inside the worktree:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

## 5. Mandatory Pre-Commit Code Review & Learnings

Before running `git commit`:

1. Activate and follow the **`code-reviewer`** skill ([`.agents/skills/code-reviewer/SKILL.md`](.agents/skills/code-reviewer/SKILL.md)):
   - Stage changes and pass all five quality gates in Section 4.
   - Run the multi-agent specialist review workflow (`review_workflow.py` via `run_workflow`).
   - Triage and fix valid `P1_CRITICAL` and `P2_IMPORTANT` findings (bounded at max 2 rounds), then stamp the staged diff via `stamp_review.py`.
2. A `PreToolUse` hook ([`.agents/hooks.json`](.agents/hooks.json)) enforces this gate on `git commit`. Never bypass it with `SKIP_REVIEW=1` unless the user explicitly instructs you to.

### Compounding Review Learnings

- Before implementing non-trivial changes, check [`.agents/review-learnings.md`](.agents/review-learnings.md) to avoid repeating known project pitfalls.
- When a pre-commit review catches a recurring, non-obvious pattern, record a brief rule in [`.agents/review-learnings.md`](.agents/review-learnings.md).
