#!/usr/bin/env python3
"""Antigravity PreToolUse hook gating `git commit` on a passing pre-commit review.

Reads the PreToolUse payload from stdin (camelCase protojson) and emits:
  - {"decision": "allow"} when the command is not a `git commit`, uses the
    explicit `SKIP_REVIEW=1` escape hatch, has nothing staged, or matches a
    fresh `PASS` review stamp in `.git/bhookh-review-stamp.json`.
  - {"decision": "deny", "reason": "..."} otherwise.
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

STAMP_FILENAME = "bhookh-review-stamp.json"
STAMP_TTL_SECONDS = 3600  # 60 minutes
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
CHAIN_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")


def _allow() -> int:
    print(json.dumps({"decision": "allow"}))
    return 0


def _deny(reason: str) -> int:
    print(json.dumps({"decision": "deny", "reason": reason}))
    return 0


def _find_git_commit_segment(command_line: str) -> tuple[list[str], bool] | None:
    """Return (tokens_after_commit, skip_review) if any shell segment runs `git commit`."""
    global_skip = False
    for segment in CHAIN_SPLIT_RE.split(command_line):
        segment = segment.strip()
        if not segment:
            continue
        try:
            tokens = shlex.split(segment)
        except ValueError:
            tokens = segment.split()
        if not tokens:
            continue

        idx = 0
        seg_skip = global_skip
        # Consume leading env assignments like SKIP_REVIEW=1 or FOO=bar
        while idx < len(tokens) and ENV_ASSIGN_RE.match(tokens[idx]):
            if tokens[idx] == "SKIP_REVIEW=1":
                seg_skip = True
            idx += 1
        # Handle `export SKIP_REVIEW=1` in an earlier chained segment
        if idx < len(tokens) and tokens[idx] == "export":
            if any(t == "SKIP_REVIEW=1" for t in tokens[idx + 1 :]):
                global_skip = True
            continue

        if idx >= len(tokens) or Path(tokens[idx]).name != "git":
            continue
        idx += 1

        # Skip git global options before the subcommand (e.g., `-C path`, `-c k=v`, `--no-pager`)
        git_opts_with_value = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
        while idx < len(tokens) and tokens[idx].startswith("-"):
            opt = tokens[idx]
            idx += 1
            if opt in git_opts_with_value and idx < len(tokens):
                idx += 1

        if idx < len(tokens) and tokens[idx] == "commit":
            return tokens[idx + 1 :], seg_skip

    return None


def _run_git(args: list[str], cwd: Path) -> str | None:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return _allow()

    tool_call = payload.get("toolCall") or {}
    args = tool_call.get("args") or {}
    command_line = str(args.get("CommandLine") or "")
    if not command_line:
        return _allow()

    match = _find_git_commit_segment(command_line)
    if match is None:
        return _allow()

    commit_args, skip_review = match
    if skip_review:
        return _allow()

    # Allow harmless inspection flags
    if any(flag in commit_args for flag in ("--dry-run", "--help", "-h")):
        return _allow()

    # Disallow `-a` / `--all` because unstaged edits bypass staged-diff hashing
    for tok in commit_args:
        if tok == "--all" or (tok.startswith("-") and not tok.startswith("--") and "a" in tok[1:]):
            return _deny(
                "Pre-commit review gate blocked `git commit -a/--all`. "
                "Stage your intended changes explicitly with `git add`, run the "
                "`code-reviewer` skill on the staged diff, stamp it, and then commit. "
                "(User escape hatch: prefix with `SKIP_REVIEW=1`.)"
            )

    cwd_str = payload.get("cwd") or (payload.get("workspacePaths") or ["."])[0]
    cwd = Path(cwd_str).resolve()

    git_dir_raw = _run_git(["rev-parse", "--git-dir"], cwd)
    if not git_dir_raw:
        return _allow()
    git_dir = Path(git_dir_raw.strip())
    if not git_dir.is_absolute():
        git_dir = (cwd / git_dir).resolve()

    staged_files_raw = _run_git(["diff", "--cached", "--name-only"], cwd)
    if staged_files_raw is None:
        return _allow()
    staged_files = [line.strip() for line in staged_files_raw.splitlines() if line.strip()]
    if not staged_files:
        # Let git itself report "nothing to commit"
        return _allow()

    staged_diff = _run_git(["diff", "--cached", "--no-ext-diff"], cwd)
    if staged_diff is None:
        return _allow()
    current_hash = hashlib.sha256(staged_diff.encode("utf-8")).hexdigest()

    stamp_file = git_dir / STAMP_FILENAME
    if not stamp_file.exists():
        return _deny(
            "Pre-commit review gate: no passing review stamp found for the staged diff. "
            "Run the `code-reviewer` skill (deterministic checks -> multi-agent review "
            "workflow -> fix P1/P2 findings -> `stamp_review.py write --verdict PASS`) "
            "before committing. (User escape hatch: `SKIP_REVIEW=1 git commit ...`)"
        )

    try:
        stamp = json.loads(stamp_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _deny(
            "Pre-commit review gate: review stamp is unreadable. "
            "Re-run the `code-reviewer` skill before committing."
        )

    age = int(time.time()) - int(stamp.get("timestamp", 0))
    if age > STAMP_TTL_SECONDS:
        return _deny(
            f"Pre-commit review gate: review stamp expired ({age}s old, limit {STAMP_TTL_SECONDS}s). "
            "Re-run the `code-reviewer` skill before committing."
        )

    if stamp.get("verdict") != "PASS":
        return _deny(
            f"Pre-commit review gate: last review verdict was {stamp.get('verdict')!r}. "
            "Fix remaining P1/P2 findings, re-verify, and stamp with `--verdict PASS`."
        )

    if stamp.get("diff_hash") != current_hash:
        return _deny(
            "Pre-commit review gate: staged diff changed since the last review stamp. "
            "Re-run the `code-reviewer` skill (or Round 2 verification) and re-stamp "
            "before committing."
        )

    return _allow()


if __name__ == "__main__":
    raise SystemExit(main())
