# Implementation Plan: Worktree-Based Agentic Development Workflow (`wt`)

**Branch**: `wt-worktree-workflow` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Note**: This plan was generated via the `/speckit-plan` workflow.

## Summary

Implement a zero-dependency, executable Bash workflow script at `scripts/wt` for managing isolated git worktrees under `<dirname(primary_root)>/.bhookh/tmp`, an always-on root agent policy in `AGENTS.md`, and a fast, deterministic, offline pytest suite in `tests/unit/test_wt.py`. The script supports `start`, `stop`, `list`, `status`, and `prune` with `--json` output, dynamic path resolution identical from both the primary repo and any worktree, secret-safe `.env` copying (`0600`, never symlinked), TCP port allocation in `8001–8099`, and fail-fast safety guards on teardown.

## Technical Context

**Language/Version**: Bash 5+ (`#!/usr/bin/env bash`, `set -euo pipefail`) with `python3` (3.12+, already required by `bhookh`) for JSON serialization and TCP port probing; Python 3.12+ for tests.

**Primary Dependencies**: Zero new third-party dependencies. Uses existing system/project tools: `git` (>= 2.31), `bash`, `python3`, `uv`, `pytest`.

**Storage**: Local filesystem and Git worktree metadata only (no database).

**Testing**: `pytest` (`tests/unit/test_wt.py`) using `tmp_path` temporary git repositories; offline, deterministic, isolated from developer `.env` and primary checkout.

**Target Platform**: POSIX development environments (Linux and macOS).

**Project Type**: Developer & agent workflow CLI script + repository policy + automated unit/contract tests.

**Performance Goals**: `wt start <slug> --no-sync` completes in < 2 seconds; `tests/unit/test_wt.py` completes offline in < 10 seconds.

**Constraints**: Zero hardcoded machine paths; zero new dependencies; strict stdout JSON purity when `--json` is passed; secret-safe `.env` copy (`0600`, no symlinks); must not touch worktrees outside `<WORKTREE_BASE>`.

**Scale/Scope**: Single executable script (`scripts/wt`), single root policy file (`AGENTS.md`), single test module (`tests/unit/test_wt.py`).

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-checked after Phase 1 design.*

| Principle | Compliance | Notes |
|-----------|------------|-------|
| **I. Simplicity First (KISS & YAGNI)** | PASS | Single cohesive Bash script (`scripts/wt`) and single root `AGENTS.md` (no extra skill, no speculative config knobs, no fallback chains). |
| **II. Explicit Over Implicit & Fail-Fast** | PASS | Single documented path resolution rule (`--git-common-dir`); strict slug validation; explicit refusal on dirty/unmerged worktrees or port exhaustion; `set -euo pipefail`. |
| **III. Strict Read-Only Safety & Secret Hygiene** | PASS | `.env` is copied (never symlinked) with `chmod 600`; secrets are never printed to stdout/stderr; tests run in isolated `tmp_path` repos. |
| **IV. Clean Layering & Modular Maintainability** | PASS | Does not modify `src/bhookh/` core packages; `scripts/wt` is decomposed into small single-responsibility shell functions per subcommand; clean separation between `spec.md` (WHAT/WHY) and `plan.md` (HOW). |
| **V. Test-First (TDD) & Deterministic Testing** | PASS | `tasks.md` enforces Red–Green–Refactor: `tests/unit/test_wt.py` tests are written and observed failing before implementing `scripts/wt` and `AGENTS.md`; all tests are offline and isolated in `tmp_path`. |
| **VI. Static Code Quality & Documentation Discipline** | PASS | Test code in `tests/unit/test_wt.py` passes `ruff check`, `ruff format --check`, and `ty check`; `scripts/wt` uses clear comments explaining *why* non-obvious decisions exist; existing `pydoclint src` and `gitleaks` gates remain clean. |
| **Technical & Dependency Discipline** | PASS | Zero new runtime or dev dependencies added to `pyproject.toml`. |

**Post-Design Gate Result**: ALL GATES PASS. No violations require Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/013-wt-worktree-workflow/
├── spec.md                     # Feature specification
├── plan.md                     # This file
├── research.md                 # Phase 0 technical decisions
├── data-model.md               # Entities, field constraints, lifecycle states
├── quickstart.md               # End-to-end validation guide
├── checklists/
│   └── requirements.md         # Spec quality checklist
├── contracts/
│   └── cli-contract.md         # CLI subcommand & AGENTS.md contracts
└── tasks.md                    # Phase 2 TDD task breakdown
```

### Source Code (repository root)

```text
AGENTS.md                       # Always-on agent worktree & HITL policy
scripts/
└── wt                          # Executable Bash worktree lifecycle CLI (chmod +x)
tests/
└── unit/
    └── test_wt.py              # Offline pytest suite against tmp_path git repos
```

**Structure Decision**: Place the workflow script at `scripts/wt` (executable, independent of `.venv`), the always-on agent policy at root `AGENTS.md`, and the automated test suite at `tests/unit/test_wt.py` alongside existing unit tests. No changes to `src/bhookh/` or `pyproject.toml` are required.

## Complexity Tracking

No Constitution violations — table intentionally empty.
