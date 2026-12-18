"""Shared pytest fixtures for test isolation."""

from __future__ import annotations

from typing import Any, cast

import pytest

from bhookh.config import BhookhSettings


@pytest.fixture(autouse=True)
def _isolate_from_local_dotenv(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prevent tests from accidentally loading a developer's local ``.env``.

    Tests exercising real ``.env`` loading should decorate with
    ``@pytest.mark.use_real_dotenv``.
    """
    if request.node.get_closest_marker("use_real_dotenv") is not None:
        return
    monkeypatch.setitem(cast(dict[str, Any], BhookhSettings.model_config), "env_file", None)
