"""Multi-agent pre-commit code review workflow for bhookh.

Executed via Antigravity's `run_workflow` tool:
    run_workflow(
        ScriptPath="/abs/path/to/.agents/skills/code-reviewer/scripts/review_workflow.py",
        Args={"mode": "staged", "round": 1},
        Description="Pre-commit multi-agent code review",
    )

Architecture:
    1. Collect git diff, changed files, active spec/plan, and review learnings.
    2. Adaptively route read-only specialist `research` subagents (`model="flash"`)
       in `parallel()`, each returning strict JSON findings.
    3. Run an Adversarial Verifier (`type_name="research"`, `model="inherit"`) that
       verifies every candidate finding against actual files, drops false positives
       and confidence < 80 noise, deduplicates, and emits a structured verdict.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

MAX_DIFF_CHARS = 45_000


def _run_git(cmd: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *cmd],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(cmd)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _collect_diff(cwd: Path, mode: str, base_ref: str) -> tuple[list[str], str, str, str]:
    if mode == "staged":
        files_out = _run_git(["diff", "--cached", "--name-only"], cwd)
        stat_out = _run_git(["diff", "--cached", "--stat"], cwd)
        diff_out = _run_git(["diff", "--cached", "--no-ext-diff"], cwd)
    elif mode == "working":
        files_out = _run_git(["diff", "HEAD", "--name-only"], cwd)
        stat_out = _run_git(["diff", "HEAD", "--stat"], cwd)
        diff_out = _run_git(["diff", "HEAD", "--no-ext-diff"], cwd)
    elif mode == "range":
        files_out = _run_git(["diff", f"{base_ref}..HEAD", "--name-only"], cwd)
        stat_out = _run_git(["diff", f"{base_ref}..HEAD", "--stat"], cwd)
        diff_out = _run_git(["diff", f"{base_ref}..HEAD", "--no-ext-diff"], cwd)
    else:
        raise ValueError(f"Unsupported mode: {mode!r} (use 'staged', 'working', or 'range')")

    files = [line.strip() for line in files_out.splitlines() if line.strip()]
    diff_hash = hashlib.sha256(diff_out.encode("utf-8")).hexdigest()
    return files, stat_out.strip(), diff_out, diff_hash


def _detect_active_spec(cwd: Path) -> dict[str, str]:
    feature_json = cwd / ".specify" / "feature.json"
    if not feature_json.exists():
        return {}
    try:
        data = json.loads(feature_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    feature_dir = data.get("feature_directory")
    if not feature_dir:
        return {}
    result: dict[str, str] = {"feature_directory": str(feature_dir)}
    for name in ("spec.md", "plan.md"):
        candidate = cwd / feature_dir / name
        if candidate.exists():
            result[name] = str(candidate)
    return result


def _truncate_diff(diff_text: str) -> tuple[str, bool]:
    if len(diff_text) <= MAX_DIFF_CHARS:
        return diff_text, False
    return (
        diff_text[:MAX_DIFF_CHARS]
        + "\n\n... [DIFF TRUNCATED — use read_file on changed files for full context] ...\n",
        True,
    )


def _select_specialists(files: list[str]) -> list[dict[str, str]]:
    has_src = any(f.startswith("src/") for f in files)
    has_tests = any(f.startswith("tests/") for f in files)
    has_web = any(f.startswith("src/bhookh/web/") for f in files)

    specialists: list[dict[str, str]] = [
        {
            "id": "safety-security",
            "role": "Safety & Security Sentinel",
            "focus": (
                "Constitution Principle III (NON-NEGOTIABLE): Phase 1 read-only MCP "
                "deny-first policy (no order/checkout/payment/address-mutation tools "
                "can reach the LLM), OAuth/API key secret hygiene (never logged/printed), "
                "0600/0700 atomic token writes, Decimal for ALL money (never float), "
                "and injection/SSRF/URL safety."
            ),
        },
        {
            "id": "spec-constitution",
            "role": "Spec & Constitution Reviewer",
            "focus": (
                "Active feature spec.md/plan.md alignment (if relevant to diff), "
                "constitution governance compliance, no unjustified `# noqa` or "
                "`# type: ignore`, no unjustified new dependencies in pyproject.toml, "
                "and adherence to past lessons in .agents/review-learnings.md."
            ),
        },
    ]

    if has_src:
        specialists.extend(
            [
                {
                    "id": "correctness-silent-failure",
                    "role": "Correctness & Silent-Failure Hunter",
                    "focus": (
                        "Constitution Principle II: swallowed exceptions, broad "
                        "`except Exception`, silent fallback chains, missing Pydantic v2 "
                        "boundary validation, async/LangGraph state or MCP TaskGroup "
                        "error-unwrapping bugs, and subtle logic/cost-math bugs."
                    ),
                },
                {
                    "id": "architecture-simplicity",
                    "role": "Architecture & Simplicity Strategist",
                    "focus": (
                        "Constitution Principles I & IV: core packages (models, config, "
                        "auth, mcp, agent) MUST NOT import from cli/ or web/; thin "
                        "presentation shells; KISS & YAGNI (no speculative abstractions, "
                        "multi-tier fallbacks, god functions, or dead code)."
                    ),
                },
            ]
        )

    if has_src or has_tests:
        specialists.append(
            {
                "id": "test-contract",
                "role": "Test & Contract Auditor",
                "focus": (
                    "Constitution Principle V: behavioral test coverage for changed "
                    "logic (happy + failure + edge cases), platform fault isolation "
                    "(Swiggy vs Zomato graceful degradation), deterministic offline-safe "
                    "tests isolated from .env and local token stores, and CLI/schema "
                    "contract integrity."
                ),
            }
        )

    if has_web:
        specialists.append(
            {
                "id": "web-pwa",
                "role": "Web & PWA Specialist",
                "focus": (
                    "XSS/HTML escaping in static/app.js, SSE streaming cleanup and "
                    "error propagation in web/streaming.py, API contract alignment "
                    "with web/models.py, and PWA service worker cache safety."
                ),
            }
        )

    return specialists


# ---------------------------------------------------------------------------
# Strict JSON Schemas (enforced by agent `finish` tool)
# ---------------------------------------------------------------------------

FINDING_ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "file": {"type": "string"},
        "line_start": {"type": "integer"},
        "line_end": {"type": "integer"},
        "severity": {
            "type": "string",
            "enum": ["P1_CRITICAL", "P2_IMPORTANT", "P3_MINOR"],
        },
        "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
        "category": {"type": "string"},
        "title": {"type": "string"},
        "evidence": {"type": "string"},
        "suggested_fix": {"type": "string"},
    },
    "required": [
        "file",
        "line_start",
        "line_end",
        "severity",
        "confidence",
        "category",
        "title",
        "evidence",
        "suggested_fix",
    ],
}

SPECIALIST_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reviewer_id": {"type": "string"},
        "findings": {"type": "array", "items": FINDING_ITEM_SCHEMA},
        "notes": {"type": "string"},
    },
    "required": ["reviewer_id", "findings", "notes"],
}

VERIFIED_REPORT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "CHANGES_REQUESTED"]},
        "summary": {"type": "string"},
        "verified_findings": {"type": "array", "items": FINDING_ITEM_SCHEMA},
        "dropped_count": {"type": "integer"},
        "dropped_reasons": {"type": "array", "items": {"type": "string"}},
        "suggested_learning": {
            "type": "string",
            "description": (
                "Empty string unless a genuinely recurring, non-obvious project "
                "pitfall was found that merits adding to .agents/review-learnings.md."
            ),
        },
    },
    "required": [
        "verdict",
        "summary",
        "verified_findings",
        "dropped_count",
        "dropped_reasons",
        "suggested_learning",
    ],
}

# ---------------------------------------------------------------------------
# Main Workflow Execution
# ---------------------------------------------------------------------------

workspace = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
mode = str(args.get("mode", "staged"))
base_ref = str(args.get("base_ref", "HEAD"))
review_round = int(args.get("round", 1))
previous_findings = args.get("previous_findings", [])

phase("Collect Diff & Context")
changed_files, diff_stat, raw_diff, diff_hash = _collect_diff(workspace, mode, base_ref)

if not changed_files:
    empty_report = {
        "verdict": "PASS",
        "mode": mode,
        "round": review_round,
        "diff_hash": diff_hash,
        "changed_files": [],
        "specialists_run": [],
        "summary": f"No changed files found for mode={mode!r}.",
        "verified_findings": [],
        "dropped_count": 0,
        "dropped_reasons": [],
        "suggested_learning": "",
    }
    log("No changes to review.")
    print(json.dumps(empty_report, indent=2))
else:
    diff_for_prompt, was_truncated = _truncate_diff(raw_diff)
    active_spec = _detect_active_spec(workspace)
    specialists = _select_specialists(changed_files)

    constitution_path = workspace / ".specify" / "memory" / "constitution.md"
    rubrics_path = (
        workspace / ".agents" / "skills" / "code-reviewer" / "references" / "reviewer-rubrics.md"
    )
    learnings_path = workspace / ".agents" / "review-learnings.md"

    log(
        f"Round {review_round} | mode={mode} | {len(changed_files)} file(s) | "
        f"diff_hash={diff_hash[:12]} | routing {len(specialists)} specialist(s): "
        + ", ".join(s["id"] for s in specialists)
    )

    round_context = ""
    if review_round > 1 and previous_findings:
        round_context = (
            f"\nThis is REVIEW ROUND {review_round}. Previously raised findings were:\n"
            + json.dumps(previous_findings, indent=2)
            + "\nFocus on verifying those issues are properly fixed and checking for regressions.\n"
        )

    spec_context = ""
    if active_spec:
        spec_context = f"Active feature files (read if relevant to diff): {json.dumps(active_spec)}\n"

    def _build_specialist_prompt(spec: dict[str, str]) -> str:
        return (
            f"You are the **{spec['role']}** (`{spec['id']}`) for the `bhookh` repository.\n"
            f"Your scope: {spec['focus']}\n\n"
            f"Read these project references as needed:\n"
            f"- Constitution: {constitution_path}\n"
            f"- Reviewer Rubrics: {rubrics_path}\n"
            f"- Review Learnings: {learnings_path} (if it exists)\n"
            f"{spec_context}"
            f"{round_context}\n"
            "STRICT RULES:\n"
            "1. Stay strictly inside your specialty — do not duplicate other reviewers.\n"
            "2. NEVER report formatting, import order, docstring syntax, or lint issues "
            "already enforced by ruff, ty, pydoclint, or gitleaks.\n"
            "3. NEVER report pre-existing issues in untouched lines unless this diff "
            "directly worsens or depends on them.\n"
            "4. Verify every finding by reading the actual file around the diff lines so "
            "your `file`, `line_start`, `line_end`, and `evidence` are 100% accurate.\n"
            "5. Only emit findings with honest confidence >= 70 (the Verifier drops < 80). "
            "If the diff is clean for your specialty, return an empty `findings` list.\n\n"
            f"Changed files ({len(changed_files)}):\n"
            + "\n".join(f"- {f}" for f in changed_files)
            + f"\n\nDiff stat:\n{diff_stat}\n\n"
            f"Git diff ({mode}{' — TRUNCATED' if was_truncated else ''}):\n"
            f"```diff\n{diff_for_prompt}\n```\n"
        )

    phase(f"Specialist Review Squad (Round {review_round})")
    specialist_results = await parallel(
        specialists,
        lambda s: agent(
            _build_specialist_prompt(s),
            schema=SPECIALIST_OUTPUT_SCHEMA,
            role=s["role"],
            type_name="research",
            model="flash",
        ),
    )

    candidate_findings: list[dict[str, Any]] = []
    for res in specialist_results:
        rid = res.get("reviewer_id", "unknown")
        items = res.get("findings", [])
        log(f"[{rid}] emitted {len(items)} candidate finding(s)")
        for item in items:
            enriched = dict(item)
            enriched["source_reviewer"] = rid
            candidate_findings.append(enriched)

    phase(f"Adversarial Verification & Ranking (Round {review_round})")
    if not candidate_findings:
        verified_report = {
            "verdict": "PASS",
            "summary": "All specialist reviewers found zero issues.",
            "verified_findings": [],
            "dropped_count": 0,
            "dropped_reasons": [],
            "suggested_learning": "",
        }
        log("Zero candidate findings — skipping verifier, verdict=PASS.")
    else:
        verifier_prompt = (
            "You are the **Adversarial Verifier & Deduplicator** for `bhookh` pre-commit review.\n"
            f"Review rubrics: {rubrics_path}\n"
            f"Constitution: {constitution_path}\n\n"
            "Your mission is to ELIMINATE FALSE POSITIVES and produce a crisp, high-signal report.\n"
            "For EVERY candidate finding below:\n"
            "1. Use `read_file` to inspect the actual cited file and surrounding context.\n"
            "2. Try to REFUTE the finding. DROP it if:\n"
            "   - The reviewer misread the code or missed a guard/check elsewhere.\n"
            "   - Verified confidence is < 80.\n"
            "   - It is already caught by ruff, ty, pydoclint, or gitleaks.\n"
            "   - It is a pre-existing issue untouched by the diff.\n"
            "   - It proposes speculative over-engineering (violating Principle I: KISS/YAGNI).\n"
            "3. Deduplicate overlapping findings across reviewers (keep highest severity & best evidence).\n"
            "4. Sort remaining `verified_findings` by severity (P1_CRITICAL, P2_IMPORTANT, P3_MINOR) "
            "then descending confidence.\n"
            "5. Set `verdict` to `PASS` if there are 0 P1_CRITICAL and 0 P2_IMPORTANT verified findings; "
            "otherwise `CHANGES_REQUESTED`.\n\n"
            f"Changed files:\n"
            + "\n".join(f"- {f}" for f in changed_files)
            + f"\n\nCandidate findings ({len(candidate_findings)}):\n"
            f"```json\n{json.dumps(candidate_findings, indent=2)}\n```\n"
        )
        verified_report = await agent(
            verifier_prompt,
            schema=VERIFIED_REPORT_SCHEMA,
            role="Adversarial Verifier",
            type_name="research",
            model="inherit",
        )

    final_output = {
        "verdict": verified_report["verdict"],
        "mode": mode,
        "round": review_round,
        "diff_hash": diff_hash,
        "changed_files": changed_files,
        "specialists_run": [s["id"] for s in specialists],
        "summary": verified_report["summary"],
        "verified_findings": verified_report["verified_findings"],
        "dropped_count": verified_report["dropped_count"],
        "dropped_reasons": verified_report["dropped_reasons"],
        "suggested_learning": verified_report["suggested_learning"],
    }

    p1 = sum(1 for f in final_output["verified_findings"] if f["severity"] == "P1_CRITICAL")
    p2 = sum(1 for f in final_output["verified_findings"] if f["severity"] == "P2_IMPORTANT")
    p3 = sum(1 for f in final_output["verified_findings"] if f["severity"] == "P3_MINOR")
    log(
        f"Verdict={final_output['verdict']} | P1={p1} P2={p2} P3={p3} | "
        f"dropped={final_output['dropped_count']}"
    )
    print(json.dumps(final_output, indent=2))
