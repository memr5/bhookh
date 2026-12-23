---
name: code-reviewer
description: >-
  Runs an automated multi-agent pre-commit code review workflow before committing
  changes. Dispatches parallel read-only specialist reviewers (safety/security,
  correctness/silent-failures, architecture/simplicity, tests/contracts,
  spec/constitution, and conditional web/PWA), filters false positives through an
  adversarial verifier (confidence >= 80), guides structured triage and fixes by
  the main agent (max 2 rounds), and stamps the staged diff so git commit is
  unblocked. Use before every git commit or whenever the user asks for a code
  review.
---

# Pre-Commit Multi-Agent Code Review

Automated, shift-left code review pipeline tailored to `bhookh`, combining:
- **Deterministic Floor** (`ruff`, `ty`, `pydoclint`, `pytest`) before any LLM review
- **Parallel Read-Only Specialist Squad** via `run_workflow` (fresh context, no author bias)
- **Adversarial Verifier** (Anthropic `code-review` pattern: confidence `>= 80`, deduplication, zero linter noise)
- **Structured Fix Loop** (Obra `receiving-code-review` pattern: verify before accepting, max 2 rounds)
- **Compounding Learnings** (Every Compound Engineering pattern: `.agents/review-learnings.md`)

For detailed specialist criteria and confidence scoring rules, see
[reviewer-rubrics.md](./references/reviewer-rubrics.md).

---

## Workflow Steps

### Step 0: Stage Changes & Run the Deterministic Floor

Never spend reviewer tokens on issues that static checks or tests already catch.

1. Check `git status` and stage the intended changes (`git add <files>`).
2. Run the full deterministic quality gate:
   ```bash
   uv run ruff check src tests && uv run ruff format --check src tests && uv run ty check && uv run pydoclint src && uv run pytest
   ```
3. If any check fails, fix it, re-stage, and re-run until the deterministic floor is **100% green**.

### Step 1: Launch the Multi-Agent Review Workflow (Round 1)

Invoke `run_workflow` with the reusable Python orchestrator:

- **`ScriptPath`**: `<workspace>/.agents/skills/code-reviewer/scripts/review_workflow.py`
- **`Args`**: `{"mode": "staged", "round": 1}`
- **`Description`**: `"Pre-commit multi-agent code review (Round 1)"`

The script automatically:
- Extracts `git diff --cached`, changed file list, active feature spec (`.specify/feature.json`), and `.agents/review-learnings.md`.
- Routes the right specialist `research` subagents (`model="flash"`) in `parallel()`.
- Runs the Adversarial Verifier (`model="inherit"`) to verify every finding against actual files, drop anything with confidence `< 80`, and deduplicate.
- Prints a structured JSON report with `verdict` (`PASS` or `CHANGES_REQUESTED`) and ranked findings (`P1_CRITICAL`, `P2_IMPORTANT`, `P3_MINOR`).

### Step 2: Receive & Triage Findings (`receiving-code-review` Discipline)

Do **not** blindly accept or blindly dismiss reviewer findings:

1. **Verify every `P1_CRITICAL` and `P2_IMPORTANT` finding** by reading the cited lines.
2. **Fix all valid `P1_CRITICAL` and `P2_IMPORTANT` findings** cleanly and minimally (respecting Principle I: KISS/YAGNI).
3. **Push back with concrete evidence** if a finding is factually wrong, misreads framework behavior, or proposes speculative over-engineering. Record your technical rebuttal for the final summary.
4. **`P3_MINOR` findings**: Fix if trivial (< 5 lines, zero risk); otherwise note for later.

### Step 3: Re-Verify Fixes (Bounded at Max 2 Rounds)

- If Round 1 returned `PASS` (no valid `P1_CRITICAL` or `P2_IMPORTANT` findings): skip directly to Step 4.
- If you edited files to fix `P1_CRITICAL` / `P2_IMPORTANT` findings:
  1. Re-stage all edited files (`git add ...`).
  2. Re-run the **Deterministic Floor** (`ruff`, `ty`, `pydoclint`, `pytest`).
  3. Run **Round 2** of `review_workflow.py` with:
     ```json
     {
       "mode": "staged",
       "round": 2,
       "previous_findings": ["<short titles of findings you fixed or rebutted>"]
     }
     ```
  4. **Hard Loop Cap**: Never exceed 2 review rounds. If a `P1_CRITICAL` blocker still remains after Round 2, **stop and escalate to the user** with both the verifier's concern and your analysis.

### Step 4: Compound Learnings & Stamp the Staged Diff

1. **Compound (optional, high-signal only)**: If the review uncovered a non-obvious, recurring pitfall worth remembering for future commits, append a concise 2–3 line rule to `.agents/review-learnings.md` and stage it (or leave it for a separate commit if unrelated).
2. **Write the review stamp** so the `PreToolUse` git-commit gate unlocks for this exact staged diff:
   ```bash
   python3 .agents/skills/code-reviewer/scripts/stamp_review.py write \
     --verdict PASS \
     --round <1_or_2> \
     --p1 0 --p2 0 --p3 <count> \
     --summary "<concise 1-line summary>"
   ```
   > Any subsequent edit or `git add` changes the staged diff SHA-256 hash and automatically invalidates the stamp.

### Step 5: Commit & Report

1. Run `git commit -m "<message>"` (the `PreToolUse` hook verifies the stamp and allows the commit).
2. Present a concise review summary to the user:
   - Reviewers run & verdict
   - `P1`/`P2` issues fixed (with `file:line`)
   - Any false positives rebutted with evidence
   - Any `P3` notes or new entries added to `.agents/review-learnings.md`

---

## Emergency Escape Hatch

Only when the user explicitly asks to bypass the review gate (e.g., WIP commit or docs typo):
```bash
SKIP_REVIEW=1 git commit -m "..."
```
Never use `SKIP_REVIEW=1` on your own initiative.
