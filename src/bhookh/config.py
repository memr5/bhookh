"""Environment and endpoint configuration for bhookh."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import langsmith as ls
from langsmith.utils import LangSmithUserError
from pydantic import Field, HttpUrl, SecretStr, TypeAdapter, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LangSmithAgentEnvironment = Literal["local", "development", "staging", "production"]

DEFAULT_MODEL = "google_genai:gemini-2.5-flash"
DEFAULT_SWIGGY_MCP_URL = "https://mcp.swiggy.com/food"
DEFAULT_ZOMATO_MCP_URL = "https://mcp-server.zomato.com/mcp"
DEFAULT_MCP_SCOPES: tuple[str, ...] = ("mcp:tools",)

DEFAULT_LANGSMITH_ENDPOINT = "https://apac.api.smith.langchain.com"
DEFAULT_LANGSMITH_AGENT_ID = "bhookh"
DEFAULT_LANGSMITH_AGENT_ENVIRONMENT: LangSmithAgentEnvironment = "local"

_VALID_LANGSMITH_ENVIRONMENTS: frozenset[str] = frozenset(
    {"local", "development", "staging", "production"}
)
_LEGACY_PROJECT_FIELDS: tuple[tuple[str, str], ...] = (
    ("langsmith_project", "LANGSMITH_PROJECT"),
    ("langchain_project", "LANGCHAIN_PROJECT"),
    ("langchain_session", "LANGCHAIN_SESSION"),
)
_HTTP_URL_ADAPTER: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)

_PROVIDER_KEY_FIELDS: dict[str, str] = {
    "google_genai": "google_api_key",
    "openai": "openai_api_key",
    "anthropic": "anthropic_api_key",
}


def _is_truthy_flag(value: Any) -> bool:
    """Interpret raw env/kwarg boolean flag values prior to Pydantic validation.

    Args:
        value: Raw flag value from environment, ``.env``, or constructor kwargs.

    Returns:
        ``True`` if the value represents an enabled boolean flag, else ``False``.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "t", "yes", "y", "on"}
    return False


def _is_valid_http_url(value: Any) -> bool:
    """Return True if ``value`` parses as an ``http://`` or ``https://`` URL.

    Args:
        value: Candidate endpoint URL value.

    Returns:
        ``True`` when ``value`` is a valid HTTP or HTTPS URL string, else ``False``.
    """
    if not isinstance(value, str):
        return False
    try:
        parsed = _HTTP_URL_ADAPTER.validate_python(value)
    except ValidationError:
        return False
    return parsed.scheme in {"http", "https"}


class BhookhSettings(BaseSettings):
    """Resolved runtime configuration for the bhookh CLI.

    Loads values from process environment variables and an optional ``.env``
    file in the current working directory.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    config_dir: Path = Field(default_factory=lambda: Path.home() / ".config" / "bhookh")
    xdg_config_home: Path | None = Field(default=None, exclude=True)
    model: str = DEFAULT_MODEL
    swiggy_mcp_url: str = DEFAULT_SWIGGY_MCP_URL
    zomato_mcp_url: str = DEFAULT_ZOMATO_MCP_URL
    zomato_redirect_uri: str | None = None
    google_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None

    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_endpoint: str = DEFAULT_LANGSMITH_ENDPOINT
    langsmith_workspace_id: str | None = None
    langsmith_agent_id: str = DEFAULT_LANGSMITH_AGENT_ID
    langsmith_agent_environment: LangSmithAgentEnvironment = DEFAULT_LANGSMITH_AGENT_ENVIRONMENT
    langsmith_hide_inputs: bool = False
    langsmith_hide_outputs: bool = False

    # Excluded legacy conflict detectors: fail fast when LANGSMITH_TRACING=true.
    langsmith_project: str | None = Field(default=None, exclude=True)
    langchain_project: str | None = Field(default=None, exclude=True)
    langchain_session: str | None = Field(default=None, exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _normalize_values(cls, data: Any) -> Any:
        """Strip whitespace, normalize LangSmith overrides, and resolve ``config_dir``.

        Args:
            data: Raw input mapping collected from kwargs, environment, and ``.env``.

        Returns:
            Normalized input mapping with tilde expansion, ``XDG_CONFIG_HOME`` applied,
            and disabled-mode tolerance for leftover LangSmith overrides.
        """
        if not isinstance(data, dict):
            return data

        tracing_enabled = _is_truthy_flag(data.get("langsmith_tracing"))

        cleaned: dict[str, Any] = {}
        for key, value in data.items():
            if isinstance(value, str):
                stripped = value.strip()
                if not stripped:
                    # Preserve an explicitly blank LANGSMITH_AGENT_ID when tracing is on
                    # so post-validation fails fast instead of silently defaulting to "bhookh".
                    if key == "langsmith_agent_id" and tracing_enabled:
                        cleaned[key] = ""
                    continue
                cleaned[key] = stripped
            elif value is not None:
                cleaned[key] = value

        if isinstance(cleaned.get("langsmith_agent_environment"), str):
            cleaned["langsmith_agent_environment"] = cleaned["langsmith_agent_environment"].lower()

        if isinstance(cleaned.get("langsmith_endpoint"), str):
            cleaned["langsmith_endpoint"] = cleaned["langsmith_endpoint"].rstrip("/")

        if not tracing_enabled:
            # Ignore invalid or leftover LangSmith overrides while tracing is disabled.
            for legacy_field, _ in _LEGACY_PROJECT_FIELDS:
                cleaned.pop(legacy_field, None)
            env_val = cleaned.get("langsmith_agent_environment")
            if env_val is not None and env_val not in _VALID_LANGSMITH_ENVIRONMENTS:
                cleaned.pop("langsmith_agent_environment", None)
            endpoint_val = cleaned.get("langsmith_endpoint")
            if endpoint_val is not None and not _is_valid_http_url(endpoint_val):
                cleaned.pop("langsmith_endpoint", None)

        if "xdg_config_home" in cleaned:
            cleaned["xdg_config_home"] = Path(cleaned["xdg_config_home"]).expanduser()

        if "config_dir" in cleaned:
            cleaned["config_dir"] = Path(cleaned["config_dir"]).expanduser()
        elif "xdg_config_home" in cleaned:
            cleaned["config_dir"] = cleaned["xdg_config_home"] / "bhookh"

        return cleaned

    @model_validator(mode="after")
    def _validate_langsmith_settings(self) -> BhookhSettings:
        """Fail fast on invalid or conflicting LangSmith settings when tracing is enabled.

        Returns:
            Validated ``BhookhSettings`` instance.

        Raises:
            ValueError: If tracing is enabled and required LangSmith settings are missing,
                malformed, or conflict with legacy project variables.
        """
        if not self.langsmith_tracing:
            return self

        if self.langsmith_api_key is None or not self.langsmith_api_key.get_secret_value().strip():
            msg = "LANGSMITH_API_KEY is required when LANGSMITH_TRACING=true."
            raise ValueError(msg)

        legacy_conflicts = [
            env_name for field_name, env_name in _LEGACY_PROJECT_FIELDS if getattr(self, field_name)
        ]
        if legacy_conflicts:
            vars_list = ", ".join(legacy_conflicts)
            msg = (
                f"Conflicting legacy LangSmith project variable(s) set: {vars_list}. "
                "Unset them when LANGSMITH_TRACING=true; bhookh routes traces exclusively "
                "via Agent Addressing (LANGSMITH_AGENT_ID and LANGSMITH_AGENT_ENVIRONMENT)."
            )
            raise ValueError(msg)

        if not _is_valid_http_url(self.langsmith_endpoint):
            msg = (
                f"Invalid LANGSMITH_ENDPOINT {self.langsmith_endpoint!r}: "
                "must be a valid http:// or https:// URL."
            )
            raise ValueError(msg)

        if not self.langsmith_agent_id.strip():
            msg = "LANGSMITH_AGENT_ID must not be blank when LANGSMITH_TRACING=true."
            raise ValueError(msg)

        try:
            ls.agent_address(self.langsmith_agent_id, self.langsmith_agent_environment)
        except (ValueError, LangSmithUserError) as exc:
            msg = (
                f"Invalid LANGSMITH_AGENT_ID ({self.langsmith_agent_id!r}) or "
                f"LANGSMITH_AGENT_ENVIRONMENT ({self.langsmith_agent_environment!r}): {exc}"
            )
            raise ValueError(msg) from exc

        return self

    @property
    def tokens_path(self) -> Path:
        """Path to the 0600 JSON token store file."""
        return self.config_dir / "tokens.json"

    def provider_api_key(self, model_name: str) -> str | None:
        """Return the configured API key for a model's provider prefix, if set.

        Args:
            model_name: ``provider:model`` identifier whose provider key should be resolved.

        Returns:
            Plaintext API key string if configured for the provider, otherwise ``None``.
        """
        provider = model_name.split(":", 1)[0] if ":" in model_name else ""
        field_name = _PROVIDER_KEY_FIELDS.get(provider)
        if field_name is None:
            return None
        secret: SecretStr | None = getattr(self, field_name)
        return secret.get_secret_value() if secret is not None else None


def get_settings() -> BhookhSettings:
    """Load current runtime settings from environment variables and ``.env``.

    Returns:
        A populated ``BhookhSettings`` instance.
    """
    return BhookhSettings()
