"""Contract tests for the `bhookh serve` CLI command."""

from __future__ import annotations

from unittest.mock import MagicMock

from typer.testing import CliRunner

from bhookh.cli.app import app

runner = CliRunner()


def test_serve_command_help_lists_expected_options() -> None:
    result = runner.invoke(app, ["serve", "--help"], env={"NO_COLOR": "1", "TERM": "dumb"})
    assert result.exit_code == 0
    assert "--host" in result.stdout
    assert "--port" in result.stdout
    assert "--model" in result.stdout


def test_serve_command_defaults_to_loopback_8000(monkeypatch) -> None:
    mock_run = MagicMock()
    monkeypatch.setattr("bhookh.cli.serve_cmd.uvicorn.run", mock_run)

    result = runner.invoke(app, ["serve"])
    assert result.exit_code == 0
    mock_run.assert_called_once()
    _, kwargs = mock_run.call_args
    assert kwargs["host"] == "127.0.0.1"
    assert kwargs["port"] == 8000


def test_serve_command_forwards_custom_host_port_and_model(monkeypatch) -> None:
    mock_run = MagicMock()
    monkeypatch.setattr("bhookh.cli.serve_cmd.uvicorn.run", mock_run)
    captured_model: list[str | None] = []

    def _fake_create_web_app(*, settings, model_name: str):
        captured_model.append(model_name)
        assert settings is not None
        return MagicMock()

    monkeypatch.setattr("bhookh.cli.serve_cmd.create_web_app", _fake_create_web_app)

    result = runner.invoke(
        app,
        ["serve", "--host", "192.168.1.10", "--port", "9000", "--model", "gemini-2.5-flash"],
    )
    assert result.exit_code == 0
    assert captured_model == ["gemini-2.5-flash"]
    mock_run.assert_called_once()
    _, kwargs = mock_run.call_args
    assert kwargs["host"] == "192.168.1.10"
    assert kwargs["port"] == 9000


def test_serve_command_fails_fast_on_invalid_langsmith_configuration(monkeypatch) -> None:
    mock_run = MagicMock()
    monkeypatch.setattr("bhookh.cli.serve_cmd.uvicorn.run", mock_run)
    monkeypatch.setenv("LANGSMITH_TRACING", "true")

    result = runner.invoke(app, ["serve"])
    assert result.exit_code == 1
    assert "LANGSMITH_API_KEY" in result.stderr
    assert result.stdout == ""
    mock_run.assert_not_called()
