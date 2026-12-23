---

description: "Actionable, TDD-ordered task list for the wt worktree-based agentic development workflow"
---

# Tasks: Worktree-Based Agentic Development Workflow (`wt`)

**Input**: Design documents from `/specs/013-wt-worktree-workflow/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli-contract.md](./contracts/cli-contract.md), [quickstart.md](./quickstart.md)

**Tests**: REQUIRED by Constitution Principle V (Test-First / Red–Green–Refactor). Within every user story phase, test tasks MUST be written and observed failing before implementing production artifacts.

**Organization**: Tasks are grouped by user story (P1 → P2 → P3) so each increment is independently testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Exact file paths included in every task description

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create test harness scaffolding and verify isolated offline execution in `tmp_path`

- [X] T001 Create test fixtures and subprocess runner helper for temporary git repositories (`main` branch, optional `.env`, isolated `tmp_path`) in `tests/unit/test_wt.py`
- [X] T002 Create executable Bash skeleton (`#!/usr/bin/env bash`, `set -euo pipefail`, usage/help dispatch) with `chmod +x` in `scripts/wt`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared dynamic path resolution, slug validation, and JSON/port helpers required by all `scripts/wt` subcommands

**⚠️ CRITICAL**: Complete before implementing any user story subcommand

- [X] T003 Write failing unit tests for dynamic path resolution (primary repo vs linked worktree resolving identical `primary_root` and `worktree_base`, plus non-git failure) and slug validation (empty, leading `-`/`.`, `/`, `\`, `..`, whitespace) in `tests/unit/test_wt.py` and confirm RED via `uv run pytest tests/unit/test_wt.py`
- [X] T004 Implement `resolve_paths` (`git rev-parse --path-format=absolute --git-common-dir` -> `PRIMARY_ROOT` -> `WORKTREE_BASE`), `validate_slug` enforcing `Slug.value` in `data-model.md`, `find_free_port` (TCP `8001..8099` via `python3`), and `python3`-backed JSON emission helpers in `scripts/wt`

**Checkpoint**: Shared path resolution, slug validation, port probing, and JSON helpers pass foundational tests

---

## Phase 3: User Story 1 - Start an Isolated Development Workspace (Priority: P1) 🎯 MVP

**Goal**: Enable developers and agents to run `scripts/wt start <slug>` with optional `--base`, `--branch`, `--no-sync`, `--verify`, and `--json`, creating a sibling worktree with secret-safe `.env` copying and an available port in `8001–8099`.

**Independent Test**: Run `uv run pytest tests/unit/test_wt.py -k "start"` against isolated `tmp_path` git repos and verify worktree creation, `.env` copy (`0600`, not symlink), port allocation, `--base`/`--branch`/`--no-sync`/`--verify`/`--json`, invocation from inside an existing worktree (no nesting), and fast failure on invalid slugs or collisions.

### Tests for User Story 1 (TDD — Write First & Observe Failing) ⚠️

- [X] T005 [US1] Write failing tests for `wt start` happy paths (`--no-sync`, `--base`, `--branch`, `--json` schema, human output, invocation from inside a worktree without nesting, `.env` copied as regular file with `0600` permissions when present and skipped cleanly when absent) in `tests/unit/test_wt.py`
- [X] T006 [US1] Write failing tests for `wt start` port allocation (`8001..8099`, skipping an occupied port), `--verify` flag behavior (skipped by default, runs pytest when passed), and error cases (invalid slug, existing worktree/branch collision, invalid `--base`) in `tests/unit/test_wt.py` and observe RED via `uv run pytest tests/unit/test_wt.py -k "start"`

### Implementation for User Story 1

- [X] T007 [US1] Implement `cmd_start` argument parsing, collision checks (`<WORKTREE_BASE>/<slug>` and local branch), worktree creation (`git worktree add -b`), secret-safe `.env` copy with `chmod 600`, optional `uv sync --all-extras --frozen` (unless `--no-sync`), optional `uv run pytest -q` (only with `--verify`), and human/`--json` output matching `StartResult.worktree_path`, `StartResult.branch`, `StartResult.base`, and `StartResult.port` in `data-model.md` (and `contracts/cli-contract.md`) in `scripts/wt`
- [X] T008 [US1] Verify all US1 tests pass (GREEN) via `uv run pytest tests/unit/test_wt.py -k "start"`

**Checkpoint**: User Story 1 (`wt start`) is complete and independently verifiable as the MVP

---

## Phase 4: User Story 2 - Inspect Workspace Context and List Active Workspaces (Priority: P2)

**Goal**: Provide `scripts/wt status [--json]` and `scripts/wt list [--json]` so agents and developers can detect whether they are in a worktree and inspect all managed worktrees under `<WORKTREE_BASE>`.

**Independent Test**: Run `uv run pytest tests/unit/test_wt.py -k "status or list"` to verify `status` in primary repo vs worktree (and detached HEAD) and `list` filtering, dirty detection, and ahead/behind counts relative to `main`.

### Tests for User Story 2 (TDD — Write First & Observe Failing) ⚠️

- [X] T009 [US2] Write failing tests for `wt status` (primary repo `is_worktree=false`, linked worktree `is_worktree=true`, detached HEAD, human and `--json` output) and `wt list` (empty state `[]`, clean/dirty state, ahead/behind counts vs `main`, exclusion of primary repo and external worktrees outside `<WORKTREE_BASE>`, human and `--json` output) in `tests/unit/test_wt.py` and observe RED via `uv run pytest tests/unit/test_wt.py -k "status or list"`

### Implementation for User Story 2

- [X] T010 [US2] Implement `cmd_status` emitting human and `--json` output matching `WorkspaceStatus.is_worktree`, `WorkspaceStatus.primary_root`, `WorkspaceStatus.current_root`, `WorkspaceStatus.worktree_base`, and `WorkspaceStatus.branch` in `data-model.md` (and `contracts/cli-contract.md`) in `scripts/wt`
- [X] T011 [US2] Implement `cmd_list` parsing `git worktree list --porcelain`, filtering strictly to `<WORKTREE_BASE>/`, computing dirty status and ahead/behind counts vs `main`, and emitting human table and `--json` array matching `WorktreeEntry.slug`, `WorktreeEntry.worktree_path`, `WorktreeEntry.branch`, `WorktreeEntry.dirty`, `WorktreeEntry.ahead`, and `WorktreeEntry.behind` in `data-model.md` (and `contracts/cli-contract.md`) in `scripts/wt`
- [X] T012 [US2] Verify all US2 tests pass (GREEN) via `uv run pytest tests/unit/test_wt.py -k "status or list"`

**Checkpoint**: User Stories 1 and 2 (`start`, `status`, `list`) are independently functional

---

## Phase 5: User Story 3 - Safely Stop and Prune Managed Workspaces (Priority: P2)

**Goal**: Provide `scripts/wt stop <slug> [--delete-branch] [--force] [--json]` with safety guards against losing uncommitted/untracked changes or unmerged commits, plus `scripts/wt prune` for stale metadata and empty orphaned directories.

**Independent Test**: Run `uv run pytest tests/unit/test_wt.py -k "stop or prune"` to verify safe refusal on dirty/untracked/unmerged worktrees, forced removal, optional branch deletion (`-d` vs `-D`), self-stop refusal, and `prune` behavior on empty vs non-empty orphaned directories.

### Tests for User Story 3 (TDD — Write First & Observe Failing) ⚠️

- [X] T013 [US3] Write failing tests for `wt stop` (refuses dirty tracked file, untracked file, unmerged commit, non-existent slug, and stopping current worktree; succeeds on clean merged worktree preserving branch by default; `--delete-branch` deletes merged branch with `-d`; `--force` overrides guards and `--force --delete-branch` deletes unmerged branch with `-D`; `--json` output) and `wt prune` (prunes stale git worktree metadata, removes orphaned empty dirs under `<WORKTREE_BASE>`, preserves non-empty dirs and active/external worktrees) in `tests/unit/test_wt.py` and observe RED via `uv run pytest tests/unit/test_wt.py -k "stop or prune"`

### Implementation for User Story 3

- [X] T014 [US3] Implement `cmd_stop` with slug validation (`Slug.value` in `data-model.md`), target verification under `<WORKTREE_BASE>`, current-worktree guard, dirty/untracked and unmerged-commit safety checks (bypassed only by `--force`), `git worktree remove` + `git worktree prune`, optional `git branch -d`/`-D` (`--delete-branch`), and human/`--json` output matching `StopResult.slug`, `StopResult.worktree_path`, `StopResult.branch`, `StopResult.removed`, and `StopResult.branch_deleted` in `data-model.md` (and `contracts/cli-contract.md`) in `scripts/wt`
- [X] T015 [US3] Implement `cmd_prune` running `git worktree prune` and removing only orphaned empty directories under `<WORKTREE_BASE>` while preserving active worktrees, non-empty directories, and external worktrees in `scripts/wt`
- [X] T016 [US3] Verify all US3 tests pass (GREEN) via `uv run pytest tests/unit/test_wt.py -k "stop or prune"`

**Checkpoint**: Full `scripts/wt` CLI (`start`, `stop`, `list`, `status`, `prune`) is complete and tested

---

## Phase 6: User Story 4 - Always-On Agent Policy Enforcement (Priority: P3)

**Goal**: Provide a concise, unambiguous root `AGENTS.md` (with no separate skill) enforcing worktree-only development, status-first check, absolute path usage, assigned server port, quality gates, constitution reference, and human-in-the-loop completion.

**Independent Test**: Run `uv run pytest tests/unit/test_wt.py -k "agents_md"` to verify `AGENTS.md` exists at repository root and contains all mandatory policy rules and quality gate commands.

### Tests for User Story 4 (TDD — Write First & Observe Failing) ⚠️

- [X] T017 [P] [US4] Write failing policy verification tests checking root `AGENTS.md` exists and includes `scripts/wt status --json`, `scripts/wt start`, `bhookh serve --port`, no in-worktree `git checkout`/`git switch`, prohibition on auto-merge/auto-push/`wt stop`, `.specify/memory/constitution.md` reference, and all five quality gate commands in `tests/unit/test_wt.py` and observe RED via `uv run pytest tests/unit/test_wt.py -k "agents_md"`

### Implementation for User Story 4

- [X] T018 [P] [US4] Author root `AGENTS.md` per the Policy Contract in `contracts/cli-contract.md` (no separate skill created) in `AGENTS.md`
- [X] T019 [US4] Verify US4 policy tests pass (GREEN) via `uv run pytest tests/unit/test_wt.py -k "agents_md"`

**Checkpoint**: All four user stories are implemented and independently verified

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: End-to-end validation, code quality gates, and final verification

- [X] T020 Refactor and verify `scripts/wt` for POSIX/Bash strict-mode cleanliness (`bash -n scripts/wt`, executable bit set, zero hardcoded machine paths, `--json` stdout purity) in `scripts/wt`
- [X] T021 Run all repository quality gates (`uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run ty check`, `uv run pydoclint src`) and quickstart validation scenarios from `specs/013-wt-worktree-workflow/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — blocks US1, US2, US3.
- **Phase 3 (US1 — `start`)**: Depends on Phase 2. MVP deliverable.
- **Phase 4 (US2 — `status`, `list`)**: Depends on Phase 2 (independent of US1 implementation, though tests may use `git worktree add` or `wt start`).
- **Phase 5 (US3 — `stop`, `prune`)**: Depends on Phase 2.
- **Phase 6 (US4 — `AGENTS.md`)**: Independent of `scripts/wt` implementation (`[P]` parallelizable with Phases 3–5).
- **Phase 7 (Polish)**: Depends on Phases 3–6 completion.

### Parallel Opportunities

- US4 (`AGENTS.md` + its tests T017/T018) touches a completely separate file (`AGENTS.md`) and can be developed in parallel with US1–US3.
- Within `scripts/wt`, subcommand functions (`cmd_start`, `cmd_status`, `cmd_list`, `cmd_stop`, `cmd_prune`) are cohesive and sequential to avoid merge conflicts in the same file.

### Implementation Strategy

1. Complete Phase 1 + Phase 2 (foundational path resolution, slug validation, port & JSON helpers).
2. Complete Phase 3 (US1 `wt start`) using strict Red–Green–Refactor — validate MVP.
3. Complete Phase 4 (US2 `wt status` & `wt list`) and Phase 5 (US3 `wt stop` & `wt prune`) using Red–Green–Refactor.
4. Complete Phase 6 (US4 root `AGENTS.md`).
5. Complete Phase 7 quality gates and quickstart validation.
