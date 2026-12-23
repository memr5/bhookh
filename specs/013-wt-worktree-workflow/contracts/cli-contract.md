# CLI Contract: `scripts/wt`

**Feature**: `013-wt-worktree-workflow` | **Date**: 2026-12-23

## Invocation

```text
./scripts/wt <subcommand> [arguments] [options]
```

- **Exit codes**:
  - `0`: Success.
  - Non-zero (`1` or `2`): Validation error, unknown subcommand/option, safety guard refusal, or underlying git/uv/pytest failure.
- **Stream discipline**:
  - When `--json` is passed, `stdout` MUST contain ONLY valid JSON (diagnostic messages and subprocess output from `git`/`uv`/`pytest` MUST be routed to `stderr`).
  - Errors MUST always be written to `stderr`.

---

## Subcommand: `start`

```text
scripts/wt start <slug> [--base <ref>] [--branch <name>] [--no-sync] [--verify] [--json]
```

- **Arguments & Options**:
  - `<slug>` (required): Validated per `Slug.value` in `data-model.md`.
  - `--base <ref>` (optional, default `main`): Base git commit/ref for the new branch.
  - `--branch <name>` (optional, default `<slug>`): Local branch name to create.
  - `--no-sync` (optional): Skip `uv sync --all-extras --frozen`.
  - `--verify` (optional): Run `uv run pytest -q` inside the new worktree after setup.
  - `--json` (optional): Emit JSON matching `StartResult`.
- **JSON Output (`stdout`)**:
  ```json
  {
    "worktree_path": "/abs/path/.bhookh/tmp/my-feature",
    "branch": "my-feature",
    "base": "main",
    "port": 8001
  }
  ```
- **Failure Modes**:
  - Invalid/missing `<slug>`, unknown option, non-existent `--base`, existing `<WORKTREE_BASE>/<slug>`, existing local branch `<branch>`, no free port in `8001..8099`, or failing `uv sync`/`pytest`.

---

## Subcommand: `stop`

```text
scripts/wt stop <slug> [--delete-branch] [--force] [--json]
```

- **Arguments & Options**:
  - `<slug>` (required): Validated per `Slug.value`.
  - `--delete-branch` (optional): Delete the local branch after worktree removal (`git branch -d`, or `-D` with `--force`).
  - `--force` (optional): Bypass dirty-tree and unmerged-commit safety checks and pass `--force` to `git worktree remove` (and `-D` if `--delete-branch` is set).
  - `--json` (optional): Emit JSON matching `StopResult`.
- **JSON Output (`stdout`)**:
  ```json
  {
    "slug": "my-feature",
    "worktree_path": "/abs/path/.bhookh/tmp/my-feature",
    "branch": "my-feature",
    "removed": true,
    "branch_deleted": false
  }
  ```
- **Failure Modes**:
  - Invalid/missing `<slug>`, worktree not found under `<WORKTREE_BASE>`, caller currently inside the target worktree, dirty/untracked files without `--force`, unmerged commits without `--force`.

---

## Subcommand: `list`

```text
scripts/wt list [--json]
```

- **Options**:
  - `--json` (optional): Emit a JSON array of `WorktreeEntry` objects (`[]` when none exist).
- **JSON Output (`stdout`)**:
  ```json
  [
    {
      "slug": "my-feature",
      "worktree_path": "/abs/path/.bhookh/tmp/my-feature",
      "branch": "my-feature",
      "dirty": false,
      "ahead": 2,
      "behind": 0
    }
  ]
  ```
- **Filtering Rule**: MUST include only active worktrees under `<WORKTREE_BASE>/`; MUST exclude the primary repository and any external worktrees outside `<WORKTREE_BASE>/`.

---

## Subcommand: `status`

```text
scripts/wt status [--json]
```

- **Options**:
  - `--json` (optional): Emit a JSON object matching `WorkspaceStatus`.
- **JSON Output (`stdout`)**:
  ```json
  {
    "is_worktree": true,
    "primary_root": "/abs/path/bhookh",
    "current_root": "/abs/path/.bhookh/tmp/my-feature",
    "worktree_base": "/abs/path/.bhookh/tmp",
    "branch": "my-feature"
  }
  ```

---

## Subcommand: `prune`

```text
scripts/wt prune
```

- **Behavior**:
  1. Runs `git worktree prune` against the primary repository.
  2. Removes orphaned **empty** directories directly under `<WORKTREE_BASE>/` that are not active worktrees.
  3. Leaves active worktrees, non-empty directories, and worktrees outside `<WORKTREE_BASE>/` untouched.

---

## Policy Contract: Root `AGENTS.md`

Root `AGENTS.md` MUST contain explicit, actionable sections covering:
1. Worktree-first rule: check `./scripts/wt status --json` first; start isolated worktrees via `./scripts/wt start <slug> --json`; never implement features/bugfixes directly on `main`.
2. In-worktree discipline: work inside the returned absolute `worktree_path`; never run `git checkout` or `git switch` inside a worktree; run `bhookh serve --port <port>` using the assigned port.
3. Human-in-the-loop completion: NEVER auto-merge, auto-push, or run `./scripts/wt stop` without explicit user approval; commit on the feature branch and report branch + absolute `worktree_path`.
4. Constitution & quality gates: link/reference `.specify/memory/constitution.md` and list all five commands:
   - `uv run pytest`
   - `uv run ruff check src tests`
   - `uv run ruff format --check src tests`
   - `uv run ty check`
   - `uv run pydoclint src`
