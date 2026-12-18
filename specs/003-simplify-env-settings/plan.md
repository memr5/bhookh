# Implementation Plan: Simplified Environment Settings Loading

**Branch**: `003-simplify-env-settings` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

## Summary

Replace the manual `python-dotenv` startup loader (`load_env()`, `find_dotenv()`, `@app.callback()`) and hand-rolled `@dataclass` / `os.environ` parsing in `src/bhookh/config.py` with a single `pydantic-settings` `BaseSettings` model (`BhookhSettings`). `BhookhSettings` natively reads `.env` from the current working directory only (removing parent-directory traversal, custom `dotenv_path` arguments, and custom unreadable-file fallback plumbing), validates and normalizes all settings in one step, stores provider API keys as `SecretStr`, and supplies the active provider's API key to `build_default_model()`.

## Technical Context

**Language/Version**: Python 3.12+
**Primary Dependencies**: `pydantic>=2.10.0`, `pydantic-settings>=2.10.0` (replacing direct `python-dotenv`), `typer>=0.15.0`, `langchain>=0.3.20`, `langchain-google-genai>=2.1.0`
**Storage**: Local filesystem (`tokens.json` at `settings.tokens_path`, optional `.env` in CWD)
**Testing**: `pytest>=8.3.5`, `pytest-asyncio>=0.26.0`, plus `ruff`, `ty`, and `pydoclint`
**Target Platform**: Linux / macOS CLI environment
**Project Type**: CLI application (`bhookh`)
**Performance Goals**: Instantaneous settings loading (<5ms per instantiation, negligible CLI startup overhead)
**Constraints**: Zero secret leakage (`SecretStr` masking), deterministic test isolation from developer `.env`, no mutation of process-global `os.environ`
**Scale/Scope**: Single configuration module (`src/bhookh/config.py`), CLI entrypoint cleanup (`src/bhookh/cli/app.py`), model factory wiring (`src/bhookh/agent/nodes.py`), test fixtures/suites, and documentation (`README.md`, `.env.example`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- No `.specify/memory/constitution.md` file exists in this repository; standard project quality gates from `pyproject.toml` apply (`ruff check`, `ruff format`, `ty check`, `pydoclint src/`, `pytest`).
- **Pre-Design Check**: Pass — simplifies architecture by removing a custom loader, removing a direct dependency (`python-dotenv`), and consolidating configuration into one typed Pydantic model.
- **Post-Design Check**: Pass — zero unnecessary abstractions, zero new external services, preserves all existing caller signatures (`get_settings()`, `BhookhSettings` attributes), and keeps test isolation clean.

## Project Structure

### Documentation (this feature)

```text
specs/003-simplify-env-settings/
├── plan.md                      # This file (/speckit-plan command output)
├── research.md                  # Phase 0 output (/speckit-plan command)
├── data-model.md                # Phase 1 output (/speckit-plan command)
├── quickstart.md                # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── config-interface.md      # Phase 1 output (/speckit-plan command)
└── tasks.md                     # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
pyproject.toml                   # Add pydantic-settings>=2.10.0; remove python-dotenv
.env.example                     # Clarify CWD-only .env loading comment if needed
README.md                        # Update .env section to reflect CWD-only loading

src/bhookh/
├── config.py                    # Replace dataclass + load_env + resolve_config_dir with BhookhSettings(BaseSettings)
├── cli/
│   └── app.py                   # Remove load_env import and @app.callback() _startup
└── agent/
    └── nodes.py                 # Pass settings.provider_api_key(chosen) to init_chat_model in build_default_model

tests/
├── conftest.py                  # Isolate tests via monkeypatch.setitem(BhookhSettings.model_config, "env_file", None)
├── unit/
│   └── test_config.py           # Update unit tests for BaseSettings CWD-only loading, parent-ignore, SecretStr, provider_api_key
└── contract/
    ├── test_auth_cli.py         # Verify CWD .env loading works via get_settings() without load_env
    └── test_compare_cli.py      # Verify CLI flag > shell > .env precedence without load_env
```

**Structure Decision**: Existing single-package `src/bhookh/` + `tests/` layout is preserved. All configuration logic remains centralized in `src/bhookh/config.py`, with minimal touchpoints in `src/bhookh/cli/app.py` and `src/bhookh/agent/nodes.py`.

## Complexity Tracking

No constitution violations or extra complexity introduced; this change is a net reduction in code and dependencies.
