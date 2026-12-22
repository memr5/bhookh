"""Unit tests for ``bhookh.config`` Pydantic settings loading and precedence."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from bhookh.agent.nodes import build_default_model
from bhookh.config import (
    DEFAULT_MODEL,
    DEFAULT_SWIGGY_MCP_URL,
    DEFAULT_ZOMATO_MCP_URL,
    BhookhSettings,
    get_settings,
)

ALL_MANAGED_VARS = (
    "CONFIG_DIR",
    "MODEL",
    "SWIGGY_MCP_URL",
    "ZOMATO_MCP_URL",
    "ZOMATO_REDIRECT_URI",
    "GOOGLE_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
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


@pytest.mark.use_real_dotenv
def test_settings_loads_cwd_dotenv_and_populates_all_fields(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    config_dir = tmp_path / "custom-config"
    (tmp_path / ".env").write_text(
        "\n".join(
            [
                f"CONFIG_DIR={config_dir}",
                "MODEL=openai:gpt-4o-mini",
                "SWIGGY_MCP_URL=https://swiggy.example/mcp",
                "ZOMATO_MCP_URL=https://zomato.example/mcp",
                "ZOMATO_REDIRECT_URI=https://app.example/callback",
                "GOOGLE_API_KEY=google-secret-key",
                "OPENAI_API_KEY=openai-secret-key",
                "UNRELATED_EXTRA_VAR=ignored-safely",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    settings = get_settings()
    assert settings.config_dir == config_dir
    assert settings.tokens_path == config_dir / "tokens.json"
    assert settings.model == "openai:gpt-4o-mini"
    assert settings.swiggy_mcp_url == "https://swiggy.example/mcp"
    assert settings.zomato_mcp_url == "https://zomato.example/mcp"
    assert settings.zomato_redirect_uri == "https://app.example/callback"
    assert settings.provider_api_key(settings.model) == "openai-secret-key"
    assert settings.provider_api_key("google_genai:gemini-2.5-flash") == "google-secret-key"
    assert settings.provider_api_key("anthropic:claude-3-5-sonnet") is None
    import inspect

    with pytest.raises(TypeError):
        inspect.signature(settings.provider_api_key).bind()


@pytest.mark.use_real_dotenv
def test_settings_ignores_parent_directory_dotenv(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / ".env").write_text("MODEL=anthropic:claude-3-5-sonnet\n", encoding="utf-8")
    subdir = tmp_path / "nested" / "dir"
    subdir.mkdir(parents=True)
    monkeypatch.chdir(subdir)

    assert get_settings().model == DEFAULT_MODEL


@pytest.mark.use_real_dotenv
def test_settings_missing_dotenv_uses_defaults_silently(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    settings = get_settings()
    assert settings.config_dir == Path.home() / ".config" / "bhookh"
    assert settings.tokens_path == Path.home() / ".config" / "bhookh" / "tokens.json"
    assert settings.model == DEFAULT_MODEL
    assert settings.swiggy_mcp_url == DEFAULT_SWIGGY_MCP_URL
    assert settings.zomato_mcp_url == DEFAULT_ZOMATO_MCP_URL
    assert settings.zomato_redirect_uri is None
    captured = capsys.readouterr()
    assert captured.err == ""


@pytest.mark.use_real_dotenv
def test_settings_empty_and_commented_values_fall_back_to_defaults(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / ".env").write_text(
        "\n".join(
            [
                "# MODEL=ignored-comment",
                "MODEL=   ",
                "SWIGGY_MCP_URL=",
                "ZOMATO_MCP_URL=",
                "ZOMATO_REDIRECT_URI=   ",
                "CONFIG_DIR=",
                "GOOGLE_API_KEY=   ",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    settings = get_settings()
    assert settings.model == DEFAULT_MODEL
    assert settings.swiggy_mcp_url == DEFAULT_SWIGGY_MCP_URL
    assert settings.zomato_mcp_url == DEFAULT_ZOMATO_MCP_URL
    assert settings.zomato_redirect_uri is None
    assert settings.config_dir == Path.home() / ".config" / "bhookh"
    assert settings.google_api_key is None


@pytest.mark.use_real_dotenv
def test_settings_expands_tilde_and_xdg_fallback(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / ".env").write_text("XDG_CONFIG_HOME=~/custom-xdg\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert get_settings().config_dir == Path.home() / "custom-xdg" / "bhookh"

    monkeypatch.setenv("CONFIG_DIR", "~/direct-bhookh")
    assert get_settings().config_dir == Path.home() / "direct-bhookh"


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


@pytest.mark.use_real_dotenv
def test_shell_env_overrides_dotenv_for_all_variables(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / ".env").write_text(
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

    settings = get_settings()
    assert settings.config_dir == shell_config
    assert settings.model == "shell:model"
    assert settings.swiggy_mcp_url == "https://shell.swiggy/mcp"
    assert settings.zomato_mcp_url == "https://shell.zomato/mcp"
    assert settings.zomato_redirect_uri == "https://shell.redirect/cb"
    assert settings.provider_api_key("google_genai:gemini-2.5-flash") == "shell-key"


@pytest.mark.use_real_dotenv
def test_api_keys_are_masked_in_repr_and_str(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / ".env").write_text("GOOGLE_API_KEY=super-secret-value\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    settings = get_settings()
    assert "super-secret-value" not in repr(settings)
    assert "super-secret-value" not in str(settings)
    assert settings.provider_api_key("google_genai:gemini-2.5-flash") == "super-secret-value"


def test_build_default_model_passes_provider_api_key(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def _fake_init_chat_model(model: str, **kwargs: Any) -> str:
        captured["model"] = model
        captured["kwargs"] = kwargs
        return "fake-llm"

    monkeypatch.setattr("bhookh.agent.nodes.init_chat_model", _fake_init_chat_model)

    settings = BhookhSettings(google_api_key=SecretStr("from-settings-key"))
    result = build_default_model(model_name=settings.model, settings=settings)
    assert result == "fake-llm"
    assert captured["model"] == DEFAULT_MODEL
    assert captured["kwargs"] == {"api_key": "from-settings-key"}

    captured.clear()
    settings_no_key = BhookhSettings()
    build_default_model(model_name=settings_no_key.model, settings=settings_no_key)
    assert captured["kwargs"] == {}
