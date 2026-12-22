# Quickstart Validation Guide: Explicit Signatures & Fail-Fast Contract Cleanup

Use these steps after implementation to verify every functional requirement and success criterion from [spec.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/spec.md) against [internal-signatures.md](file:///home/meet.ranoliya/workspace/bhookh-pstack/specs/015-explicit-signatures-cleanup/contracts/internal-signatures.md).

## Prerequisites
- Python 3.12+ and `uv` environment synced (`uv sync`).

## 1. Verify Full Automated Quality Gates
Run all repository gates from the workspace root:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

**Expected outcome**: All 5 commands exit with status `0` and zero failures/warnings.

## 2. Verify Optional Parameter & Fallback Reduction (AST Audit)
Run an AST scan across `src/bhookh/` checking functions with default parameters and `x or get_default()` expressions:

```bash
uv run python -c "
import ast
from pathlib import Path
for p in sorted(Path('src/bhookh').rglob('*.py')):
    tree = ast.parse(p.read_text())
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            d = len(n.args.defaults) + sum(1 for x in n.args.kw_defaults if x is not None)
            if d:
                print(f'{p}:{n.lineno} {n.name} ({d} defaults)')
"
```

**Expected outcome**: Only the documented boundary/domain defaults listed in `plan.md` Complexity Tracking appear (Typer CLI command functions plus `resolve_delivery_location`, `fetch_saved_addresses`, `LoopbackCallbackServer.__init__`, `LoopbackCallbackServer.wait_for_callback`, and `FileTokenStorage.__init__`'s `redirect_uri_used`). Zero test-only hooks, zero `get_settings()`/`Console()`/`AuthService()` lazy fallbacks, zero dead default-off flags, and zero `build_oauth_provider` mode flags remain.

## 3. Verify CLI Help Contracts Unchanged
```bash
uv run bhookh --help
uv run bhookh auth login --help
uv run bhookh compare --help
uv run bhookh serve --help
```

**Expected outcome**: All existing commands and optional CLI flags match their pre-refactor names, defaults, and help text.
