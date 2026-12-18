"""Unit tests for ``bhookh.config`` dotenv loading, precedence, and clean-break naming."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from bhookh.config import (
    DEFAULT_MODEL,
    DEFAULT_SWIGGY_MCP_URL,
    DEFAULT_ZOMATO_MCP_URL,
    get_settings,
    load_env,
    resolve_config_dir,
)

ALL_MANAGED_VARS = (
    "CONFIG_DIR",
    "MODEL",
    "SWIGGY_MCP_URL",
    "ZOMATO_MCP_URL",
    "ZOMATO_REDIRECT_URI",
    "GOOGLE_API_KEY",
    "XDG_CONFIG_HOME",
    "BHOOKH_CONFIG_DIR",
    "BHOOKH_MODEL",
    "BHOOKH_SWIGGY_MCP_URL",
    "BHOOKH_ZOMATO_MCP_URL",
    "BHOOKH_ZOMATO_REDIRECT_URI",
)


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear all managed and legacy env vars for deterministic config tests."""
    for key in ALL_MANAGED_VARS:
        monkeypatch.delenv(key, raising=False)


def test_load_env_discovers_cwd_and_populates_all_settings(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    config_dir = tmp_path / "custom-config"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"CONFIG_DIR={config_dir}",
                "MODEL=openai:gpt-4o-mini",
                "SWIGGY_MCP_URL=https://swiggy.example/mcp",
                "ZOMATO_MCP_URL=https://zomato.example/mcp",
                "ZOMATO_REDIRECT_URI=https://app.example/callback",
                "GOOGLE_API_KEY=secret-test-key",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    loaded = load_env()
    assert loaded == env_file

    settings = get_settings()
    assert settings.config_dir == config_dir
    assert settings.tokens_path == config_dir / "tokens.json"
    assert settings.model == "openai:gpt-4o-mini"
    assert settings.swiggy_mcp_url == "https://swiggy.example/mcp"
    assert settings.zomato_mcp_url == "https://zomato.example/mcp"
    assert settings.zomato_redirect_uri == "https://app.example/callback"
    assert os.environ.get("GOOGLE_API_KEY") == "secret-test-key"


def test_load_env_discovers_parent_directory_from_subdirectory(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("MODEL=anthropic:claude-3-5-sonnet\n", encoding="utf-8")
    subdir = tmp_path / "nested" / "dir"
    subdir.mkdir(parents=True)
    monkeypatch.chdir(subdir)

    loaded = load_env()
    assert loaded == env_file
    assert get_settings().model == "anthropic:claude-3-5-sonnet"


def test_load_env_empty_and_commented_values_fall_back_to_defaults(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "# MODEL=ignored-comment",
                "MODEL=   ",
                "SWIGGY_MCP_URL=",
                "ZOMATO_MCP_URL=",
                "ZOMATO_REDIRECT_URI=",
                "CONFIG_DIR=",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    assert load_env() == env_file
    settings = get_settings()
    assert settings.model == DEFAULT_MODEL
    assert settings.swiggy_mcp_url == DEFAULT_SWIGGY_MCP_URL
    assert settings.zomato_mcp_url == DEFAULT_ZOMATO_MCP_URL
    assert settings.zomato_redirect_uri is None
    assert settings.config_dir == Path.home() / ".config" / "bhookh"


def test_resolve_config_dir_expands_tilde_and_xdg_fallback(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("XDG_CONFIG_HOME=~/custom-xdg\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    load_env()
    assert resolve_config_dir() == Path.home() / "custom-xdg" / "bhookh"

    monkeypatch.setenv("CONFIG_DIR", "~/direct-bhookh")
    assert resolve_config_dir() == Path.home() / "direct-bhookh"


def test_load_env_missing_file_returns_none_silently(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    # Explicit non-existent path
    assert load_env(tmp_path / "does-not-exist.env") is None
    captured = capsys.readouterr()
    assert captured.err == ""


def test_load_env_unreadable_file_warns_without_leaking_secrets(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("GOOGLE_API_KEY=super-secret-value\n", encoding="utf-8")

    def _raise_permission_error(*args: object, **kwargs: object) -> bool:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("bhookh.config.load_dotenv", _raise_permission_error)

    assert load_env(env_file) is None
    captured = capsys.readouterr()
    assert "Warning: could not read .env" in captured.err
    assert "super-secret-value" not in captured.err


def test_legacy_bhookh_prefixed_vars_are_ignored(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("BHOOKH_CONFIG_DIR", str(tmp_path / "legacy"))
    monkeypatch.setenv("BHOOKH_MODEL", "legacy:model")
    monkeypatch.setenv("BHOOKH_SWIGGY_MCP_URL", "https://legacy.swiggy/mcp")
    monkeypatch.setenv("BHOOKH_ZOMATO_MCP_URL", "https://legacy.zomato/mcp")
    monkeypatch.setenv("BHOOKH_ZOMATO_REDIRECT_URI", "https://legacy.redirect/cb")

    settings = get_settings()
    assert settings.config_dir == Path.home() / ".config" / "bhookh"
    assert settings.model == DEFAULT_MODEL
    assert settings.swiggy_mcp_url == DEFAULT_SWIGGY_MCP_URL
    assert settings.zomato_mcp_url == DEFAULT_ZOMATO_MCP_URL
    assert settings.zomato_redirect_uri is None


def test_shell_env_overrides_dotenv_for_all_variables(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"CONFIG_DIR={tmp_path / 'from-dotenv'}",
                f"XDG_CONFIG_HOME={tmp_path / 'xdg-dotenv'}",
                "MODEL=dotenv:model",
                "SWIGGY_MCP_URL=https://dotenv.swiggy/mcp",
                "ZOMATO_MCP_URL=https://dotenv.zomato/mcp",
                "ZOMATO_REDIRECT_URI=https://dotenv.redirect/cb",
                "GOOGLE_API_KEY=dotenv-key",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    shell_config = tmp_path / "from-shell"
    monkeypatch.setenv("CONFIG_DIR", str(shell_config))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-shell"))
    monkeypatch.setenv("MODEL", "shell:model")
    monkeypatch.setenv("SWIGGY_MCP_URL", "https://shell.swiggy/mcp")
    monkeypatch.setenv("ZOMATO_MCP_URL", "https://shell.zomato/mcp")
    monkeypatch.setenv("ZOMATO_REDIRECT_URI", "https://shell.redirect/cb")
    monkeypatch.setenv("GOOGLE_API_KEY", "shell-key")

    load_env()
    settings = get_settings()
    assert settings.config_dir == shell_config
    assert settings.model == "shell:model"
    assert settings.swiggy_mcp_url == "https://shell.swiggy/mcp"
    assert settings.zomato_mcp_url == "https://shell.zomato/mcp"
    assert settings.zomato_redirect_uri == "https://shell.redirect/cb"
    assert os.environ.get("GOOGLE_API_KEY") == "shell-key"
    assert os.environ.get("XDG_CONFIG_HOME") == str(tmp_path / "xdg-shell")
