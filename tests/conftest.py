"""Shared pytest fixtures for test isolation."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, cast

import langsmith.utils as ls_utils
import pytest

from bhookh.config import BhookhSettings
from bhookh.observability.tracing import reset_tracing_client

_LANGSMITH_ISOLATION_VARS: tuple[str, ...] = (
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
    "LANGCHAIN_TRACING",
    "LANGCHAIN_TRACING_V2",
    "LANGSMITH_API_KEY",
    "LANGCHAIN_API_KEY",
    "LANGSMITH_ENDPOINT",
    "LANGCHAIN_ENDPOINT",
    "LANGSMITH_PROJECT",
    "LANGCHAIN_PROJECT",
    "LANGCHAIN_SESSION",
    "LANGSMITH_AGENT_ID",
    "LANGSMITH_AGENT_ENVIRONMENT",
    "LANGSMITH_HIDE_INPUTS",
    "LANGSMITH_HIDE_OUTPUTS",
    "LANGSMITH_WORKSPACE_ID",
    "HOSTED_LANGSERVE_PROJECT_NAME",
)


def _clear_langsmith_caches() -> None:
    """Clear LangSmith LRU environment caches so tests stay deterministic."""
    get_tracer_project = getattr(ls_utils, "get_tracer_project", None)
    if get_tracer_project is not None and hasattr(get_tracer_project, "cache_clear"):
        get_tracer_project.cache_clear()
    get_env_var = getattr(ls_utils, "get_env_var", None)
    if get_env_var is not None and hasattr(get_env_var, "cache_clear"):
        get_env_var.cache_clear()


@pytest.fixture(autouse=True)
def _isolate_from_local_dotenv(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    """Isolate tests from developer ``.env`` files and ambient LangSmith env vars.

    Tests exercising real ``.env`` loading should decorate with
    ``@pytest.mark.use_real_dotenv``.
    """
    for env_var in _LANGSMITH_ISOLATION_VARS:
        monkeypatch.delenv(env_var, raising=False)
    _clear_langsmith_caches()
    reset_tracing_client()

    if request.node.get_closest_marker("use_real_dotenv") is None:
        monkeypatch.setitem(cast(dict[str, Any], BhookhSettings.model_config), "env_file", None)

    try:
        yield
    finally:
        _clear_langsmith_caches()
        reset_tracing_client()
