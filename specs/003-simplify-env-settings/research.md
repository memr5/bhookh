# Research: Simplified Environment Settings Loading

**Feature**: `003-simplify-env-settings`
**Date**: 2026-12-18

## 1. Settings Model & `.env` Loading Library

- **Decision**: Use `pydantic-settings` (`BaseSettings` + `SettingsConfigDict`) with `env_file=".env"`, `env_file_encoding="utf-8"`, `extra="ignore"`, and `frozen=True`. Add `pydantic-settings>=2.10.0` as a direct dependency in `pyproject.toml` and remove `python-dotenv` from direct dependencies.
- **Rationale**:
  - `pydantic-settings` 2.16.4 is already present in the project's virtual environment (via transitive dependencies) and aligns with Pydantic 2.x already used across the codebase.
  - `BaseSettings` natively loads `.env` from the current working directory when present, silently ignores a missing `.env`, enforces precedence (`init kwargs` > `os.environ` > `.env` > field defaults), and performs typed validation in one step—eliminating `load_env()`, `find_dotenv()`, `resolve_config_dir()`, and the Typer `@app.callback()` startup hook.
  - `extra="ignore"` ensures unrecognized variables in `.env` or the shell environment never trigger validation errors.
  - `frozen=True` preserves immutability consistent with the previous `@dataclass(frozen=True, slots=True)`.
- **Alternatives considered**:
  - Keeping `python-dotenv` + `@dataclass`: Requires a separate startup call (`load_env()`), manual `os.environ.get(...).strip()` boilerplate, and mutates process-global `os.environ`.
  - Using `pydantic.BaseModel` with manual `.env` parsing: Reinvents `pydantic-settings` and adds unnecessary custom parsing code.

## 2. Empty / Whitespace-Only Values & `CONFIG_DIR` Resolution

- **Decision**: Use a `@model_validator(mode="before")` on `BhookhSettings` to strip string inputs, drop empty or whitespace-only values so field defaults apply cleanly, and resolve `config_dir` precedence (`CONFIG_DIR` → `$XDG_CONFIG_HOME/bhookh` → `~/.config/bhookh`) with tilde (`~`) expansion. Derive `tokens_path` as a read-only `@property` returning `self.config_dir / "tokens.json"`.
- **Rationale**:
  - Verified against `pydantic-settings` 2.16.4: `@model_validator(mode="before")` receives only keys explicitly provided via init kwargs, `os.environ`, or `.env` (before defaults are applied).
  - By stripping whitespace and omitting empty strings from the input mapping before field validation, `MODEL=` or `CONFIG_DIR=   ` in `.env` cleanly falls back to built-in defaults instead of setting `model=""` or `config_dir=Path(".")`.
  - Computing `tokens_path` via `@property` guarantees it is always derived from the resolved `config_dir` and cannot diverge.
- **Alternatives considered**:
  - Per-field `@field_validator` + `@model_validator(mode="after")`: With `frozen=True`, mutating `config_dir` in `mode="after"` requires `object.__setattr__`, and knowing whether `config_dir` was explicitly set vs defaulted is harder once defaults have already been populated.

## 3. Provider Credentials (`GOOGLE_API_KEY` and Alternative Providers)

- **Decision**: Declare optional `SecretStr | None = None` fields on `BhookhSettings` for standard provider keys (`google_api_key`, `openai_api_key`, `anthropic_api_key`), add a `provider_api_key(model_name: str) -> str | None` helper on `BhookhSettings`, and pass `api_key` to LangChain's `init_chat_model(chosen, api_key=...)` in `build_default_model()` when present.
- **Rationale**:
  - Unlike `load_dotenv()`, `BaseSettings` does not mutate `os.environ`. Without passing the key from `BhookhSettings` to `init_chat_model()`, a `GOOGLE_API_KEY` defined only in `.env` would not be seen by `ChatGoogleGenerativeAI`.
  - Verified `langchain.chat_models.init_chat_model` forwards `**kwargs` (including `api_key`) to the underlying chat model constructor.
  - Using Pydantic's `SecretStr` guarantees secret values are masked (`**********`) in `repr()`, `str()`, and error output, satisfying secret hygiene requirements without custom redaction logic.
- **Alternatives considered**:
  - Exporting `.env` keys into `os.environ` inside `BhookhSettings`: Reintroduces global environment mutation and defeats the clean isolation of a settings model.
  - Only supporting `GOOGLE_API_KEY`: Adding `openai_api_key` and `anthropic_api_key` is two extra optional `SecretStr` fields and preserves support for documented alternative providers in `.env.example`.

## 4. Automated Test Isolation

- **Decision**: Replace the `monkeypatch.setattr("bhookh.cli.app.load_env", ...)` stub in `tests/conftest.py` with `monkeypatch.setitem(BhookhSettings.model_config, "env_file", None)` for all tests not decorated with `@pytest.mark.use_real_dotenv`.
- **Rationale**:
  - Verified against `pydantic-settings` 2.16.4: setting `BhookhSettings.model_config["env_file"] = None` prevents `BhookhSettings()` from reading any local `.env` in the developer's workspace while keeping shell `monkeypatch.setenv(...)` overrides fully functional.
  - Tests decorated with `@pytest.mark.use_real_dotenv` (and unit tests that `monkeypatch.chdir(tmp_path)`) exercise real CWD `.env` loading cleanly.
- **Alternatives considered**:
  - Passing `_env_file=None` only in specific tests: Would allow developer `.env` files in the repo root to pollute unrelated unit/contract tests.
