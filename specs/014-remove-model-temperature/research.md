# Research: Remove Model Temperature Setting

**Feature**: `014-remove-model-temperature` | **Date**: 2026-12-24

## 1. Model Initialization Inventory

- **Decision**: Update the single model factory `build_default_model()` in `src/bhookh/agent/nodes.py` (lines 392–409).
- **Rationale**: A repository-wide search across `src/` confirms `build_default_model()` is the sole call site of `langchain.chat_models.init_chat_model` and the only place where `temperature=0` is passed:
  - Line 408: `return init_chat_model(chosen, api_key=api_key, temperature=0)` (when explicit provider API key is resolved)
  - Line 409: `return init_chat_model(chosen, temperature=0)` (when relying on ambient environment credentials)
  - Callers (`create_parse_query_node` at line 445 and `create_platform_worker_node` at line 512) both delegate directly to `build_default_model(model_name=model_name, settings=settings)`.
- **Alternatives considered**: None — no other model initialization sites or `temperature` settings exist in `src/`.

## 2. Omitting Temperature vs. Conditional or Configurable Handling

- **Decision**: Unconditionally omit the `temperature` keyword argument from both `init_chat_model(...)` calls so each provider uses its own default sampling behavior.
- **Rationale**:
  - Satisfies FR-001, FR-002, FR-003, and FR-005 directly.
  - Complies with Constitution Principle I (Simplicity First) and Principle II (Explicit Over Implicit): avoids fragile model-name allowlists/denylists or speculative configuration flags.
  - `init_chat_model(chosen, api_key=api_key)` and `init_chat_model(chosen)` pass no `temperature` parameter to the underlying LangChain chat model constructor, eliminating warnings and unsupported-parameter errors on models that reject explicit temperature values.
- **Alternatives considered**:
  - *Model/provider-specific denylist for `temperature=0`*: Rejected as brittle and high-maintenance as providers release new reasoning/default-only models.
  - *User-facing `BHOOKH_TEMPERATURE` / `--temperature` setting*: Rejected because FR-005 explicitly forbids introducing a new temperature configuration option, flag, or fallback.

## 3. Existing Test Coverage & TDD Strategy

- **Decision**: Update the two existing test suites that assert `temperature=0` and add coverage for explicit `model_name` overrides (User Story 2) before editing `src/bhookh/agent/nodes.py` (strict Red–Green–Refactor per Constitution Principle V).
- **Rationale**:
  - `tests/unit/test_config.py::test_build_default_model_passes_provider_api_key` currently asserts `captured["kwargs"] == {"api_key": "from-settings-key", "temperature": 0}` and `captured["kwargs"] == {"temperature": 0}`.
  - `tests/integration/test_comparator_graph.py::test_build_default_model_passes_temperature_zero` currently asserts `temperature=0` for both explicit-key and ambient-key paths; it should be renamed and updated to assert `temperature` is omitted, plus an explicit `model_name` override case verifying provider credential resolution is preserved without `temperature`.
  - Both test files mock `bhookh.agent.nodes.init_chat_model` and are fast, deterministic, and isolated from local `.env` and token stores (Constitution Principle V & `.agents/review-learnings.md` #4).
- **Alternatives considered**:
  - *Keeping a separate test file*: Rejected as unnecessary sprawl for a single-function change; keeping tests in the two existing test modules preserves repository organization.
