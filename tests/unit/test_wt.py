from __future__ import annotations

import json
import os
import shutil
import socket
import stat
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
WT_SCRIPT = REPO_ROOT / "scripts" / "wt"
GIT_BIN = shutil.which("git") or "/usr/bin/git"
BASH_BIN = shutil.which("bash") or "/bin/bash"


def run_git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run a git command inside cwd with deterministic author config."""
    return subprocess.run(  # noqa: S603 - controlled git invocation in isolated tmp_path tests
        [GIT_BIN, *args],
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
    )


def run_wt(
    cwd: Path,
    *args: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run scripts/wt from cwd and return the completed process."""
    proc_env = os.environ.copy()
    if env:
        proc_env.update(env)
    return subprocess.run(  # noqa: S603 - controlled invocation of repo scripts/wt in tests
        [str(WT_SCRIPT), *args],
        cwd=cwd,
        env=proc_env,
        capture_output=True,
        text=True,
    )


def parse_json_stdout(result: subprocess.CompletedProcess[str]) -> Any:
    """Assert exit 0 and parse stdout as strict JSON."""
    assert result.returncode == 0, f"stderr: {result.stderr}\nstdout: {result.stdout}"
    return json.loads(result.stdout)


@pytest.fixture
def temp_repo(tmp_path: Path) -> Path:
    """Create an isolated temporary git repository initialized on `main`."""
    workspace = tmp_path / "workspace"
    repo = workspace / "bhookh"
    repo.mkdir(parents=True)
    run_git(repo, "init", "-b", "main")
    run_git(repo, "config", "user.name", "Test User")
    run_git(repo, "config", "user.email", "test@example.com")
    (repo / "README.md").write_text("# bhookh test repo\n", encoding="utf-8")
    run_git(repo, "add", "README.md")
    run_git(repo, "commit", "-m", "initial commit")
    return repo


# --- Phase 2: Foundational tests (dynamic path resolution & slug validation) ---


def test_dynamic_path_resolution_matches_from_primary_and_linked_worktree(
    temp_repo: Path,
) -> None:
    expected_primary = str(temp_repo.resolve())
    expected_base = str((temp_repo.parent / ".bhookh" / "tmp").resolve())

    primary_data = parse_json_stdout(run_wt(temp_repo, "status", "--json"))
    assert primary_data["primary_root"] == expected_primary
    assert primary_data["current_root"] == expected_primary
    assert primary_data["worktree_base"] == expected_base
    assert primary_data["is_worktree"] is False

    linked_dir = temp_repo.parent / ".bhookh" / "tmp" / "linked-wt"
    linked_dir.parent.mkdir(parents=True, exist_ok=True)
    run_git(temp_repo, "worktree", "add", "-b", "linked-wt", str(linked_dir), "main")

    linked_data = parse_json_stdout(run_wt(linked_dir, "status", "--json"))
    assert linked_data["primary_root"] == expected_primary
    assert linked_data["current_root"] == str(linked_dir.resolve())
    assert linked_data["worktree_base"] == expected_base
    assert linked_data["is_worktree"] is True


def test_path_resolution_fails_outside_git_repo(tmp_path: Path) -> None:
    non_git = tmp_path / "plain-dir"
    non_git.mkdir()

    result = run_wt(non_git, "status", "--json")
    assert result.returncode != 0
    assert result.stderr.strip() != ""


@pytest.mark.parametrize(
    "bad_slug",
    [
        "",
        "-leading-dash",
        ".leading-dot",
        "foo/bar",
        "foo\\bar",
        "foo..bar",
        "has space",
        "has\ttab",
        "bad@char",
    ],
)
def test_slug_validation_rejects_invalid_slugs(temp_repo: Path, bad_slug: str) -> None:
    result = run_wt(temp_repo, "start", bad_slug, "--no-sync")
    assert result.returncode != 0
    assert "slug" in result.stderr.lower()
    worktree_base = temp_repo.parent / ".bhookh" / "tmp"
    assert not worktree_base.exists() or not any(worktree_base.iterdir())


# --- Phase 3: User Story 1 (`wt start`) ---


def _make_fake_uv(tmp_path: Path, *, fail_pytest: bool = False) -> tuple[dict[str, str], Path]:
    """Create a stub `uv` binary in a temp PATH dir that logs invocations."""
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir(exist_ok=True)
    log_file = tmp_path / "uv-calls.log"
    fail_code = "1" if fail_pytest else "0"
    uv_script = fake_bin / "uv"
    uv_script.write_text(
        "#!/usr/bin/env bash\n"
        f'printf "%s\\n" "$*" >> "{log_file}"\n'
        'echo "uv noisy stdout output"\n'
        'if [[ "${1:-}" == "run" && "${2:-}" == "pytest" ]]; then\n'
        f"  exit {fail_code}\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    uv_script.chmod(0o755)
    env = {"PATH": f"{fake_bin}:{os.environ.get('PATH', '')}"}
    return env, log_file


def test_start_happy_path_json_and_primary_clean(temp_repo: Path) -> None:
    started = time.monotonic()
    result = run_wt(temp_repo, "start", "my-feature", "--no-sync", "--json")
    elapsed = time.monotonic() - started

    data = parse_json_stdout(result)
    expected_path = (temp_repo.parent / ".bhookh" / "tmp" / "my-feature").resolve()
    assert data["worktree_path"] == str(expected_path)
    assert data["branch"] == "my-feature"
    assert data["base"] == "main"
    assert isinstance(data["port"], int)
    assert 8001 <= data["port"] <= 8099
    assert expected_path.is_dir()
    assert elapsed < 2.0

    # Primary repo must remain untouched
    assert run_git(temp_repo, "status", "--porcelain").stdout == ""
    assert not (expected_path / ".env").exists()


def test_start_human_output_and_custom_base_and_branch(temp_repo: Path) -> None:
    run_git(temp_repo, "checkout", "-b", "release-base")
    (temp_repo / "base.txt").write_text("from release\n", encoding="utf-8")
    run_git(temp_repo, "add", "base.txt")
    run_git(temp_repo, "commit", "-m", "release base commit")
    run_git(temp_repo, "checkout", "main")

    result = run_wt(
        temp_repo,
        "start",
        "custom-wt",
        "--base",
        "release-base",
        "--branch",
        "feat/custom-branch",
        "--no-sync",
    )
    assert result.returncode == 0, result.stderr
    expected_path = (temp_repo.parent / ".bhookh" / "tmp" / "custom-wt").resolve()
    assert str(expected_path) in result.stdout
    assert "feat/custom-branch" in result.stdout
    assert "release-base" in result.stdout
    assert (expected_path / "base.txt").read_text(encoding="utf-8") == "from release\n"
    branch = run_git(expected_path, "symbolic-ref", "--short", "HEAD").stdout.strip()
    assert branch == "feat/custom-branch"


def test_start_from_inside_worktree_creates_sibling_not_nested(temp_repo: Path) -> None:
    first = parse_json_stdout(run_wt(temp_repo, "start", "wt-one", "--no-sync", "--json"))
    first_path = Path(first["worktree_path"])

    second = parse_json_stdout(run_wt(first_path, "start", "wt-two", "--no-sync", "--json"))
    second_path = Path(second["worktree_path"])

    expected_base = (temp_repo.parent / ".bhookh" / "tmp").resolve()
    assert second_path.parent == expected_base
    assert second_path == expected_base / "wt-two"
    assert not (first_path / ".bhookh").exists()


def test_start_copies_dotenv_with_0600_permissions_not_symlink(temp_repo: Path) -> None:
    primary_env = temp_repo / ".env"
    primary_env.write_text("GEMINI_API_KEY=test-placeholder-not-real\n", encoding="utf-8")
    primary_env.chmod(0o644)

    data = parse_json_stdout(run_wt(temp_repo, "start", "env-check", "--no-sync", "--json"))
    wt_env = Path(data["worktree_path"]) / ".env"

    assert wt_env.exists()
    assert not wt_env.is_symlink()
    assert wt_env.read_text(encoding="utf-8") == primary_env.read_text(encoding="utf-8")
    mode = stat.S_IMODE(wt_env.stat().st_mode)
    assert mode == 0o600

    # Mutating worktree .env must not affect primary .env
    wt_env.write_text("MUTATED=1\n", encoding="utf-8")
    assert primary_env.read_text(encoding="utf-8") == "GEMINI_API_KEY=test-placeholder-not-real\n"


def test_start_skips_occupied_port_in_range(temp_repo: Path) -> None:
    # Bind the lowest free port in 8001..8099 and ensure wt skips it
    bound_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    bound_port: int | None = None
    try:
        for candidate in range(8001, 8100):
            try:
                bound_sock.bind(("127.0.0.1", candidate))
                bound_sock.listen(1)
                bound_port = candidate
                break
            except OSError:
                continue
        assert bound_port is not None

        data = parse_json_stdout(run_wt(temp_repo, "start", "port-skip", "--no-sync", "--json"))
        assert 8001 <= data["port"] <= 8099
        assert data["port"] != bound_port
    finally:
        bound_sock.close()


def test_start_fails_fast_on_port_exhaustion(temp_repo: Path) -> None:
    sockets: list[socket.socket] = []
    try:
        for port in range(8001, 8100):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.bind(("127.0.0.1", port))
                sock.listen(1)
                sockets.append(sock)
            except OSError:
                sock.close()

        result = run_wt(temp_repo, "start", "port-full", "--no-sync", "--json")
        assert result.returncode != 0
        assert "port" in result.stderr.lower()
        assert not (temp_repo.parent / ".bhookh" / "tmp" / "port-full").exists()
    finally:
        for sock in sockets:
            sock.close()


def test_start_sync_default_and_verify_flag(temp_repo: Path, tmp_path: Path) -> None:
    env, log_file = _make_fake_uv(tmp_path)

    # Default runs `uv sync --all-extras --frozen`, skips pytest, keeps JSON stdout pure
    data = parse_json_stdout(run_wt(temp_repo, "start", "sync-default", "--json", env=env))
    assert data["branch"] == "sync-default"
    calls = log_file.read_text(encoding="utf-8").splitlines()
    assert calls == ["sync --all-extras --frozen"]

    # With --verify, runs both sync and pytest
    log_file.write_text("", encoding="utf-8")
    data2 = parse_json_stdout(
        run_wt(temp_repo, "start", "sync-verify", "--verify", "--json", env=env)
    )
    assert data2["branch"] == "sync-verify"
    calls2 = log_file.read_text(encoding="utf-8").splitlines()
    assert calls2 == ["sync --all-extras --frozen", "run pytest -q"]

    # Failing pytest with --verify causes non-zero exit
    fail_env, _ = _make_fake_uv(tmp_path, fail_pytest=True)
    fail_res = run_wt(
        temp_repo, "start", "verify-fail", "--no-sync", "--verify", "--json", env=fail_env
    )
    assert fail_res.returncode != 0


def test_start_error_cases(temp_repo: Path) -> None:
    # Missing slug
    missing = run_wt(temp_repo, "start")
    assert missing.returncode != 0

    # Invalid --base ref
    bad_base = run_wt(temp_repo, "start", "bad-base-wt", "--base", "does-not-exist", "--no-sync")
    assert bad_base.returncode != 0
    assert not (temp_repo.parent / ".bhookh" / "tmp" / "bad-base-wt").exists()

    # Unknown option
    unknown_opt = run_wt(temp_repo, "start", "opt-wt", "--unknown-flag", "--no-sync")
    assert unknown_opt.returncode != 0

    # Existing worktree directory collision
    parse_json_stdout(run_wt(temp_repo, "start", "dup-wt", "--no-sync", "--json"))
    dup_dir = run_wt(temp_repo, "start", "dup-wt", "--branch", "dup-branch-2", "--no-sync")
    assert dup_dir.returncode != 0

    # Existing local branch collision
    dup_branch = run_wt(temp_repo, "start", "other-wt", "--branch", "dup-wt", "--no-sync")
    assert dup_branch.returncode != 0
    assert not (temp_repo.parent / ".bhookh" / "tmp" / "other-wt").exists()


# --- Phase 4: User Story 2 (`wt status` & `wt list`) ---


def test_status_primary_worktree_detached_and_human_output(temp_repo: Path) -> None:
    expected_primary = str(temp_repo.resolve())
    expected_base = str((temp_repo.parent / ".bhookh" / "tmp").resolve())

    # Primary repo JSON & human output
    primary_json = parse_json_stdout(run_wt(temp_repo, "status", "--json"))
    assert primary_json == {
        "is_worktree": False,
        "primary_root": expected_primary,
        "current_root": expected_primary,
        "worktree_base": expected_base,
        "branch": "main",
    }
    primary_human = run_wt(temp_repo, "status")
    assert primary_human.returncode == 0
    assert expected_primary in primary_human.stdout
    assert expected_base in primary_human.stdout
    assert "main" in primary_human.stdout

    # Linked worktree JSON
    started = parse_json_stdout(run_wt(temp_repo, "start", "status-wt", "--no-sync", "--json"))
    wt_path = Path(started["worktree_path"])
    wt_json = parse_json_stdout(run_wt(wt_path, "status", "--json"))
    assert wt_json == {
        "is_worktree": True,
        "primary_root": expected_primary,
        "current_root": str(wt_path.resolve()),
        "worktree_base": expected_base,
        "branch": "status-wt",
    }

    # Detached HEAD in worktree reports branch: None in JSON and detached in human output
    run_git(wt_path, "checkout", "--detach", "HEAD")
    detached_json = parse_json_stdout(run_wt(wt_path, "status", "--json"))
    assert detached_json["is_worktree"] is True
    assert detached_json["branch"] is None
    detached_human = run_wt(wt_path, "status")
    assert detached_human.returncode == 0
    assert "detached" in detached_human.stdout.lower()


def test_list_empty_state_json_and_human(temp_repo: Path) -> None:
    empty_json = parse_json_stdout(run_wt(temp_repo, "list", "--json"))
    assert empty_json == []

    empty_human = run_wt(temp_repo, "list")
    assert empty_human.returncode == 0
    assert empty_human.stdout.strip() != ""


def test_list_filters_managed_worktrees_and_reports_dirty_and_divergence(temp_repo: Path) -> None:
    # Create an external worktree outside <WORKTREE_BASE> — must be excluded from list
    external_wt = temp_repo.parent / "bhookh-external-manual"
    run_git(temp_repo, "worktree", "add", "-b", "external-branch", str(external_wt), "main")

    # Create two managed worktrees
    wt_clean_info = parse_json_stdout(run_wt(temp_repo, "start", "wt-clean", "--no-sync", "--json"))
    wt_dirty_info = parse_json_stdout(run_wt(temp_repo, "start", "wt-dirty", "--no-sync", "--json"))
    wt_clean = Path(wt_clean_info["worktree_path"])
    wt_dirty = Path(wt_dirty_info["worktree_path"])

    # Make wt-clean 2 commits ahead of main
    (wt_clean / "a.txt").write_text("one\n", encoding="utf-8")
    run_git(wt_clean, "add", "a.txt")
    run_git(wt_clean, "commit", "-m", "feat one")
    (wt_clean / "b.txt").write_text("two\n", encoding="utf-8")
    run_git(wt_clean, "add", "b.txt")
    run_git(wt_clean, "commit", "-m", "feat two")

    # Make main 1 commit ahead so both worktrees are 1 behind main
    (temp_repo / "main-only.txt").write_text("main update\n", encoding="utf-8")
    run_git(temp_repo, "add", "main-only.txt")
    run_git(temp_repo, "commit", "-m", "main commit")

    # Make wt-dirty dirty with an untracked file and detached HEAD to test detached list entry
    (wt_dirty / "untracked.txt").write_text("wip\n", encoding="utf-8")

    entries = parse_json_stdout(run_wt(temp_repo, "list", "--json"))
    by_slug = {entry["slug"]: entry for entry in entries}

    assert set(by_slug.keys()) == {"wt-clean", "wt-dirty"}
    assert by_slug["wt-clean"] == {
        "slug": "wt-clean",
        "worktree_path": str(wt_clean.resolve()),
        "branch": "wt-clean",
        "dirty": False,
        "ahead": 2,
        "behind": 1,
    }
    assert by_slug["wt-dirty"] == {
        "slug": "wt-dirty",
        "worktree_path": str(wt_dirty.resolve()),
        "branch": "wt-dirty",
        "dirty": True,
        "ahead": 0,
        "behind": 1,
    }

    # Human output shows both managed worktrees and excludes external
    human = run_wt(temp_repo, "list")
    assert human.returncode == 0
    assert "wt-clean" in human.stdout
    assert "wt-dirty" in human.stdout
    assert "bhookh-external-manual" not in human.stdout

    # Detached HEAD worktree in list reports branch: None
    run_git(wt_clean, "checkout", "--detach", "HEAD")
    detached_entries = parse_json_stdout(run_wt(wt_clean, "list", "--json"))
    detached_by_slug = {entry["slug"]: entry for entry in detached_entries}
    assert detached_by_slug["wt-clean"]["branch"] is None


# --- Phase 5: User Story 3 (`wt stop` & `wt prune`) ---


def _local_branch_exists(repo: Path, branch: str) -> bool:
    return (
        run_git(
            repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False
        ).returncode
        == 0
    )


def test_stop_refuses_dirty_untracked_unmerged_nonexistent_and_self(temp_repo: Path) -> None:
    # Non-existent slug
    missing = run_wt(temp_repo, "stop", "does-not-exist")
    assert missing.returncode != 0

    # Dirty tracked modification
    wt_dirty_info = parse_json_stdout(
        run_wt(temp_repo, "start", "dirty-tracked", "--no-sync", "--json")
    )
    wt_dirty = Path(wt_dirty_info["worktree_path"])
    (wt_dirty / "README.md").write_text("modified\n", encoding="utf-8")
    res_tracked = run_wt(temp_repo, "stop", "dirty-tracked")
    assert res_tracked.returncode != 0
    assert wt_dirty.exists()
    assert _local_branch_exists(temp_repo, "dirty-tracked")

    # Untracked file
    wt_untracked_info = parse_json_stdout(
        run_wt(temp_repo, "start", "dirty-untracked", "--no-sync", "--json")
    )
    wt_untracked = Path(wt_untracked_info["worktree_path"])
    (wt_untracked / "new.txt").write_text("untracked\n", encoding="utf-8")
    res_untracked = run_wt(temp_repo, "stop", "dirty-untracked")
    assert res_untracked.returncode != 0
    assert wt_untracked.exists()

    # Unmerged commit
    wt_unmerged_info = parse_json_stdout(
        run_wt(temp_repo, "start", "unmerged-wt", "--no-sync", "--json")
    )
    wt_unmerged = Path(wt_unmerged_info["worktree_path"])
    (wt_unmerged / "feat.txt").write_text("unmerged work\n", encoding="utf-8")
    run_git(wt_unmerged, "add", "feat.txt")
    run_git(wt_unmerged, "commit", "-m", "unmerged feature commit")
    res_unmerged = run_wt(temp_repo, "stop", "unmerged-wt")
    assert res_unmerged.returncode != 0
    assert wt_unmerged.exists()
    assert _local_branch_exists(temp_repo, "unmerged-wt")

    # Stopping the worktree caller is currently standing in MUST be refused even with --force
    wt_self_info = parse_json_stdout(run_wt(temp_repo, "start", "self-wt", "--no-sync", "--json"))
    wt_self = Path(wt_self_info["worktree_path"])
    res_self = run_wt(wt_self, "stop", "self-wt")
    assert res_self.returncode != 0
    assert wt_self.exists()
    res_self_force = run_wt(wt_self, "stop", "self-wt", "--force")
    assert res_self_force.returncode != 0
    assert wt_self.exists()


def test_stop_clean_merged_preserves_branch_by_default_and_deletes_with_flag(
    temp_repo: Path,
) -> None:
    # Clean merged worktree — branch preserved by default
    wt1_info = parse_json_stdout(run_wt(temp_repo, "start", "merged-keep", "--no-sync", "--json"))
    wt1 = Path(wt1_info["worktree_path"])
    stop1 = parse_json_stdout(run_wt(temp_repo, "stop", "merged-keep", "--json"))
    assert stop1 == {
        "slug": "merged-keep",
        "worktree_path": str(wt1.resolve()),
        "branch": "merged-keep",
        "removed": True,
        "branch_deleted": False,
    }
    assert not wt1.exists()
    assert _local_branch_exists(temp_repo, "merged-keep")

    # Clean merged worktree with --delete-branch deletes branch safely via -d
    wt2_info = parse_json_stdout(run_wt(temp_repo, "start", "merged-del", "--no-sync", "--json"))
    wt2 = Path(wt2_info["worktree_path"])
    (wt2 / "merged.txt").write_text("ok\n", encoding="utf-8")
    run_git(wt2, "add", "merged.txt")
    run_git(wt2, "commit", "-m", "merged commit")
    run_git(temp_repo, "merge", "--ff-only", "merged-del")

    stop2 = parse_json_stdout(run_wt(temp_repo, "stop", "merged-del", "--delete-branch", "--json"))
    assert stop2 == {
        "slug": "merged-del",
        "worktree_path": str(wt2.resolve()),
        "branch": "merged-del",
        "removed": True,
        "branch_deleted": True,
    }
    assert not wt2.exists()
    assert not _local_branch_exists(temp_repo, "merged-del")


def test_stop_force_overrides_guards_and_deletes_unmerged_branch(temp_repo: Path) -> None:
    # --force removes dirty/unmerged worktree while keeping branch when --delete-branch omitted
    wt1_info = parse_json_stdout(run_wt(temp_repo, "start", "force-keep", "--no-sync", "--json"))
    wt1 = Path(wt1_info["worktree_path"])
    (wt1 / "wip.txt").write_text("wip\n", encoding="utf-8")
    run_git(wt1, "add", "wip.txt")
    run_git(wt1, "commit", "-m", "unmerged commit")
    (wt1 / "dirty.txt").write_text("untracked\n", encoding="utf-8")

    stop1 = parse_json_stdout(run_wt(temp_repo, "stop", "force-keep", "--force", "--json"))
    assert stop1["removed"] is True
    assert stop1["branch_deleted"] is False
    assert not wt1.exists()
    assert _local_branch_exists(temp_repo, "force-keep")

    # --force --delete-branch removes dirty/unmerged worktree and force-deletes branch (-D)
    wt2_info = parse_json_stdout(run_wt(temp_repo, "start", "force-del", "--no-sync", "--json"))
    wt2 = Path(wt2_info["worktree_path"])
    (wt2 / "wip2.txt").write_text("wip2\n", encoding="utf-8")
    run_git(wt2, "add", "wip2.txt")
    run_git(wt2, "commit", "-m", "unmerged commit 2")

    stop2 = parse_json_stdout(
        run_wt(temp_repo, "stop", "force-del", "--force", "--delete-branch", "--json")
    )
    assert stop2 == {
        "slug": "force-del",
        "worktree_path": str(wt2.resolve()),
        "branch": "force-del",
        "removed": True,
        "branch_deleted": True,
    }
    assert not wt2.exists()
    assert not _local_branch_exists(temp_repo, "force-del")


def test_stop_detached_head_and_human_output(temp_repo: Path) -> None:
    wt_info = parse_json_stdout(run_wt(temp_repo, "start", "detached-stop", "--no-sync", "--json"))
    wt_path = Path(wt_info["worktree_path"])
    run_git(wt_path, "checkout", "--detach", "HEAD")

    stop_json = parse_json_stdout(run_wt(temp_repo, "stop", "detached-stop", "--json"))
    assert stop_json["branch"] is None
    assert stop_json["removed"] is True
    assert stop_json["branch_deleted"] is False

    # Human output smoke test
    parse_json_stdout(run_wt(temp_repo, "start", "human-stop", "--no-sync", "--json"))
    human = run_wt(temp_repo, "stop", "human-stop")
    assert human.returncode == 0
    assert "human-stop" in human.stdout


def test_prune_cleans_stale_metadata_and_empty_dirs_only(temp_repo: Path) -> None:
    worktree_base = (temp_repo.parent / ".bhookh" / "tmp").resolve()

    # Active managed worktree — must survive prune
    active_info = parse_json_stdout(run_wt(temp_repo, "start", "active-wt", "--no-sync", "--json"))
    active_path = Path(active_info["worktree_path"])

    # External worktree outside WORKTREE_BASE — must survive prune
    external_path = temp_repo.parent / "bhookh-external-keep"
    run_git(temp_repo, "worktree", "add", "-b", "external-keep", str(external_path), "main")

    # Stale worktree whose directory was manually deleted
    stale_info = parse_json_stdout(run_wt(temp_repo, "start", "stale-wt", "--no-sync", "--json"))
    stale_path = Path(stale_info["worktree_path"])
    shutil.rmtree(stale_path)
    assert "stale-wt" in run_git(temp_repo, "worktree", "list").stdout

    # Orphaned empty dir under WORKTREE_BASE — must be removed
    empty_orphan = worktree_base / "empty-orphan"
    empty_orphan.mkdir(parents=True)

    # Orphaned non-empty dir under WORKTREE_BASE — must be preserved
    nonempty_orphan = worktree_base / "nonempty-orphan"
    nonempty_orphan.mkdir(parents=True)
    (nonempty_orphan / "keep.txt").write_text("important\n", encoding="utf-8")

    result = run_wt(temp_repo, "prune")
    assert result.returncode == 0, result.stderr

    assert "stale-wt" not in run_git(temp_repo, "worktree", "list").stdout
    assert not empty_orphan.exists()
    assert nonempty_orphan.exists()
    assert (nonempty_orphan / "keep.txt").exists()
    assert active_path.exists()
    assert external_path.exists()


# --- Phase 6: User Story 4 (Root `AGENTS.md` Policy Contract) ---


def test_agents_md_enforces_worktree_policy_and_quality_gates() -> None:
    agents_md = REPO_ROOT / "AGENTS.md"
    assert agents_md.is_file(), "Root AGENTS.md must exist"

    content = agents_md.read_text(encoding="utf-8")

    # Worktree-first workflow commands & discipline
    assert "scripts/wt status --json" in content
    assert "scripts/wt start" in content
    assert "worktree_path" in content
    assert "bhookh serve --port" in content
    assert "git checkout" in content
    assert "git switch" in content

    # Human-in-the-loop completion boundaries
    assert "scripts/wt stop" in content
    lower = content.lower()
    assert "merge" in lower
    assert "push" in lower

    # Constitution & all five required quality gates
    assert ".specify/memory/constitution.md" in content
    assert "uv run pytest" in content
    assert "uv run ruff check src tests" in content
    assert "uv run ruff format --check src tests" in content
    assert "uv run ty check" in content
    assert "uv run pydoclint src" in content
