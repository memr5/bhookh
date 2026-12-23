#!/usr/bin/env python3
"""Manage the staged-diff review stamp stored in `.git/bhookh-review-stamp.json`.

Both the `code-reviewer` skill and the `PreToolUse` git-commit gate use this
canonical SHA-256 hash of `git diff --cached --no-ext-diff` so any edit or
re-staging after review automatically invalidates the stamp.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

STAMP_FILENAME = "bhookh-review-stamp.json"
DEFAULT_TTL_SECONDS = 3600  # 60 minutes


def _run_git(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def get_git_dir(cwd: Path) -> Path:
    raw = _run_git(["rev-parse", "--git-dir"], cwd).strip()
    path = Path(raw)
    return path if path.is_absolute() else (cwd / path).resolve()


def compute_staged_diff_hash(cwd: Path) -> tuple[str, list[str]]:
    files_raw = _run_git(["diff", "--cached", "--name-only"], cwd)
    files = [line.strip() for line in files_raw.splitlines() if line.strip()]
    diff_raw = _run_git(["diff", "--cached", "--no-ext-diff"], cwd)
    digest = hashlib.sha256(diff_raw.encode("utf-8")).hexdigest()
    return digest, files


def stamp_path(cwd: Path) -> Path:
    return get_git_dir(cwd) / STAMP_FILENAME


def cmd_write(args: argparse.Namespace) -> int:
    cwd = Path(args.cwd).resolve()
    digest, files = compute_staged_diff_hash(cwd)
    if not files:
        print("Error: no staged changes found (`git diff --cached` is empty).", file=sys.stderr)
        return 1

    payload = {
        "diff_hash": digest,
        "staged_files": files,
        "verdict": args.verdict,
        "round": args.round,
        "p1_count": args.p1,
        "p2_count": args.p2,
        "p3_count": args.p3,
        "summary": args.summary,
        "timestamp": int(time.time()),
    }
    target = stamp_path(cwd)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Stamped {target} (verdict={args.verdict}, diff_hash={digest[:12]}, files={len(files)})")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    cwd = Path(args.cwd).resolve()
    digest, files = compute_staged_diff_hash(cwd)
    if not files:
        print("No staged changes.")
        return 0

    target = stamp_path(cwd)
    if not target.exists():
        print("MISSING: no pre-commit review stamp found.", file=sys.stderr)
        return 1

    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"INVALID: unreadable review stamp ({exc}).", file=sys.stderr)
        return 1

    age = int(time.time()) - int(data.get("timestamp", 0))
    if age > args.ttl:
        print(f"EXPIRED: review stamp is {age}s old (TTL={args.ttl}s).", file=sys.stderr)
        return 1

    if data.get("verdict") != "PASS":
        print(f"BLOCKED: last review verdict was {data.get('verdict')!r}.", file=sys.stderr)
        return 1

    if data.get("diff_hash") != digest:
        print("STALE: staged diff changed since the last review stamp.", file=sys.stderr)
        return 1

    print(f"VALID: diff_hash={digest[:12]}, round={data.get('round')}, age={age}s")
    return 0


def cmd_clear(args: argparse.Namespace) -> int:
    target = stamp_path(Path(args.cwd).resolve())
    if target.exists():
        target.unlink()
        print(f"Removed {target}")
    else:
        print("No stamp to remove.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage bhookh pre-commit review stamp.")
    parser.add_argument("--cwd", default=".", help="Repository directory (default: current dir)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_write = sub.add_parser("write", help="Write a review stamp for the current staged diff.")
    p_write.add_argument("--verdict", required=True, choices=["PASS", "CHANGES_REQUESTED"])
    p_write.add_argument("--round", type=int, default=1)
    p_write.add_argument("--p1", type=int, default=0)
    p_write.add_argument("--p2", type=int, default=0)
    p_write.add_argument("--p3", type=int, default=0)
    p_write.add_argument("--summary", default="")
    p_write.set_defaults(func=cmd_write)

    p_check = sub.add_parser("check", help="Check whether the current staged diff has a valid stamp.")
    p_check.add_argument("--ttl", type=int, default=DEFAULT_TTL_SECONDS)
    p_check.set_defaults(func=cmd_check)

    p_clear = sub.add_parser("clear", help="Remove any existing review stamp.")
    p_clear.set_defaults(func=cmd_clear)

    parsed = parser.parse_args()
    return int(parsed.func(parsed))


if __name__ == "__main__":
    raise SystemExit(main())
