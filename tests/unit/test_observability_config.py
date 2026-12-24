"""Unit tests for LangSmith observability settings on ``BhookhSettings``."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from bhookh.config import (
    DEFAULT_LANGSMITH_AGENT_ENVIRONMENT,
    DEFAULT_LANGSMITH_AGENT_ID,
    DEFAULT_LANGSMITH_ENDPOINT,
    BhookhSettings,
    get_settings,
)

LANGSMITH_ENV_VARS = (
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
    "LANGCHAIN_TRACING",
    "LANGCHAIN_TRACING_V2",
    "LANGSMITH_API_KEY",
    "LANGCHAIN_API_KEY",
    "LANGSMITH_ENDPOINT",
    "LANGCHAIN_ENDPOINT",
    "LANGSMITH_WORKSPACE_ID",
    "LANGSMITH_AGENT_ID",
    "LANGSMITH_AGENT_ENVIRONMENT",
    "LANGSMITH_HIDE_INPUTS",
    "LANGSMITH_HIDE_OUTPUTS",
    "LANGSMITH_PROJECT",
    "LANGCHAIN_PROJECT",
    "LANGCHAIN_SESSION",
    "HOSTED_LANGSERVE_PROJECT_NAME",
)


@pytest.fixture
def clean_langsmith_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear all LangSmith and legacy LangChain env vars before each test."""
    for key in LANGSMITH_ENV_VARS:
        monkeypatch.delenv(key, raising=False)


def test_langsmith_defaults_disabled_with_apac_and_local_agent(
    clean_langsmith_env: None,
) -> None:
    settings = BhookhSettings()

    assert DEFAULT_LANGSMITH_ENDPOINT == "https://apac.api.smith.langchain.com"
    assert DEFAULT_LANGSMITH_AGENT_ID == "bhookh"
    assert DEFAULT_LANGSMITH_AGENT_ENVIRONMENT == "local"

    assert settings.langsmith_tracing is False
    assert settings.langsmith_api_key is None
    assert settings.langsmith_endpoint == "https://apac.api.smith.langchain.com"
    assert settings.langsmith_workspace_id is None
    assert settings.langsmith_agent_id == "bhookh"
    assert settings.langsmith_agent_environment == "local"
    assert settings.langsmith_hide_inputs is False
    assert settings.langsmith_hide_outputs is False

    dumped = settings.model_dump()
    assert "langsmith_project" not in dumped
    assert "langchain_project" not in dumped
    assert "langchain_session" not in dumped


@pytest.mark.parametrize(
    ("raw_env", "expected"),
    [
        ("local", "local"),
        ("LOCAL", "local"),
        ("  Development ", "development"),
        ("STAGING", "staging"),
        ("Production", "production"),
    ],
)
def test_langsmith_enabled_accepts_case_normalized_standard_environments(
    clean_langsmith_env: None,
    monkeypatch: pytest.MonkeyPatch,
    raw_env: str,
    expected: str,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2_pt_test_secret_value")
    monkeypatch.setenv("LANGSMITH_AGENT_ENVIRONMENT", raw_env)

    settings = get_settings()
    assert settings.langsmith_tracing is True
    assert settings.langsmith_agent_environment == expected


def test_langsmith_endpoint_strips_trailing_slash_and_supports_us_eu_and_workspace_id(
    clean_langsmith_env: None,
) -> None:
    us = BhookhSettings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("lsv2_pt_test_secret_value"),
        langsmith_endpoint="https://api.smith.langchain.com/",
        langsmith_workspace_id="ws-1234-5678",
        langsmith_hide_inputs=True,
        langsmith_hide_outputs=True,
    )
    assert us.langsmith_endpoint == "https://api.smith.langchain.com"
    assert us.langsmith_workspace_id == "ws-1234-5678"
    assert us.langsmith_hide_inputs is True
    assert us.langsmith_hide_outputs is True

    eu = BhookhSettings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("lsv2_pt_test_secret_value"),
        langsmith_endpoint="https://eu.api.smith.langchain.com///",
    )
    assert eu.langsmith_endpoint == "https://eu.api.smith.langchain.com"


def test_langsmith_api_key_is_masked_in_repr_and_str(clean_langsmith_env: None) -> None:
    secret = "lsv2_pt_super_secret_token_value"
    settings = BhookhSettings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr(secret),
    )
    assert secret not in repr(settings)
    assert secret not in str(settings)
    assert settings.langsmith_api_key is not None
    assert settings.langsmith_api_key.get_secret_value() == secret


def test_disabled_mode_tolerates_invalid_or_leftover_langsmith_overrides(
    clean_langsmith_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGSMITH_AGENT_ENVIRONMENT", "not-a-valid-env")
    monkeypatch.setenv("LANGSMITH_AGENT_ID", "")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "not-a-valid-url")
    monkeypatch.setenv("LANGSMITH_PROJECT", "legacy-proj")
    monkeypatch.setenv("LANGCHAIN_PROJECT", "legacy-lc-proj")
    monkeypatch.setenv("LANGCHAIN_SESSION", "legacy-session")

    settings = get_settings()
    assert settings.langsmith_tracing is False
    assert settings.langsmith_endpoint == DEFAULT_LANGSMITH_ENDPOINT
    assert settings.langsmith_agent_id == DEFAULT_LANGSMITH_AGENT_ID
    assert settings.langsmith_agent_environment == DEFAULT_LANGSMITH_AGENT_ENVIRONMENT


def test_enabled_mode_fails_fast_when_api_key_missing_or_blank(
    clean_langsmith_env: None,
) -> None:
    with pytest.raises(ValidationError, match="LANGSMITH_API_KEY"):
        BhookhSettings(langsmith_tracing=True)

    with pytest.raises(ValidationError, match="LANGSMITH_API_KEY"):
        BhookhSettings(langsmith_tracing=True, langsmith_api_key=SecretStr("   "))


def test_enabled_mode_fails_fast_on_blank_or_invalid_agent_id(
    clean_langsmith_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2_pt_test_secret_value")
    monkeypatch.setenv("LANGSMITH_AGENT_ID", "")

    with pytest.raises(ValidationError, match="LANGSMITH_AGENT_ID"):
        get_settings()

    monkeypatch.setenv("LANGSMITH_AGENT_ID", "   ")
    with pytest.raises(ValidationError, match="LANGSMITH_AGENT_ID"):
        get_settings()

    for bad_id in ("Bhookh_App", "has spaces", "-starts-with-dash", "a" * 64):
        monkeypatch.setenv("LANGSMITH_AGENT_ID", bad_id)
        with pytest.raises(ValidationError, match="LANGSMITH_AGENT_ID"):
            get_settings()


def test_enabled_mode_fails_fast_on_unsupported_environment(
    clean_langsmith_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2_pt_test_secret_value")
    monkeypatch.setenv("LANGSMITH_AGENT_ENVIRONMENT", "qa")

    with pytest.raises(ValidationError):
        get_settings()


@pytest.mark.parametrize(
    "bad_url", ["not-a-url", "ftp://example.com", "apac.api.smith.langchain.com"]
)
def test_enabled_mode_fails_fast_on_malformed_endpoint(
    clean_langsmith_env: None,
    bad_url: str,
) -> None:
    with pytest.raises(ValidationError, match="LANGSMITH_ENDPOINT"):
        BhookhSettings(
            langsmith_tracing=True,
            langsmith_api_key=SecretStr("lsv2_pt_test_secret_value"),
            langsmith_endpoint=bad_url,
        )


@pytest.mark.parametrize(
    "legacy_var",
    ["LANGSMITH_PROJECT", "LANGCHAIN_PROJECT", "LANGCHAIN_SESSION"],
)
def test_enabled_mode_fails_fast_on_conflicting_legacy_project_env_var(
    clean_langsmith_env: None,
    monkeypatch: pytest.MonkeyPatch,
    legacy_var: str,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2_pt_test_secret_value")
    monkeypatch.setenv(legacy_var, "legacy-project-name")

    with pytest.raises(ValidationError, match=legacy_var):
        get_settings()


@pytest.mark.use_real_dotenv
def test_enabled_mode_fails_fast_on_legacy_project_var_in_dotenv_and_respects_shell_precedence(
    clean_langsmith_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    dotenv_key = "lsv2_pt_" + "0" * 16
    (tmp_path / ".env").write_text(
        "\n".join(
            [
                "LANGSMITH_TRACING=true",
                f"LANGSMITH_API_KEY={dotenv_key}",
                "LANGSMITH_AGENT_ENVIRONMENT=local",
                "LANGSMITH_PROJECT=legacy-from-dotenv",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValidationError, match="LANGSMITH_PROJECT"):
        get_settings()

    # Without legacy var, shell overrides .env cleanly
    (tmp_path / ".env").write_text(
        "\n".join(
            [
                "LANGSMITH_TRACING=true",
                f"LANGSMITH_API_KEY={dotenv_key}",
                "LANGSMITH_AGENT_ENVIRONMENT=local",
                "LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LANGSMITH_AGENT_ENVIRONMENT", "production")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "https://eu.api.smith.langchain.com/")

    settings = get_settings()
    assert settings.langsmith_tracing is True
    assert settings.langsmith_api_key is not None
    assert settings.langsmith_api_key.get_secret_value() == dotenv_key
    assert settings.langsmith_agent_environment == "production"
    assert settings.langsmith_endpoint == "https://eu.api.smith.langchain.com"
