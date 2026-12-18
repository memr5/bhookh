"""Shared pytest fixtures for test isolation."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_from_local_dotenv(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prevent CLI tests from accidentally loading a developer's local ``.env``.

    Tests exercising real ``.env`` loading via the CLI should decorate with
    ``@pytest.mark.use_real_dotenv``.
    """
    if request.node.get_closest_marker("use_real_dotenv") is not None:
        return
    monkeypatch.setattr("bhookh.cli.app.load_env", lambda dotenv_path=None: None)
