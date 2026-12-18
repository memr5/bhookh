"""Environment and endpoint configuration for bhookh."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODEL = "google_genai:gemini-2.5-flash"
DEFAULT_SWIGGY_MCP_URL = "https://mcp.swiggy.com/food"
DEFAULT_ZOMATO_MCP_URL = "https://mcp-server.zomato.com/mcp"
DEFAULT_MCP_SCOPES: tuple[str, ...] = ("mcp:tools",)

_PROVIDER_KEY_FIELDS: dict[str, str] = {
    "google_genai": "google_api_key",
    "openai": "openai_api_key",
    "anthropic": "anthropic_api_key",
}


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

    @model_validator(mode="before")
    @classmethod
    def _normalize_values(cls, data: Any) -> Any:
        """Strip whitespace, ignore empty values, and resolve ``config_dir``.

        Args:
            data: Raw input mapping collected from kwargs, environment, and ``.env``.

        Returns:
            Normalized input mapping with tilde expansion and ``XDG_CONFIG_HOME`` applied.
        """
        if not isinstance(data, dict):
            return data

        cleaned: dict[str, Any] = {}
        for key, value in data.items():
            if isinstance(value, str):
                stripped = value.strip()
                if not stripped:
                    continue
                cleaned[key] = stripped
            elif value is not None:
                cleaned[key] = value

        if "xdg_config_home" in cleaned:
            cleaned["xdg_config_home"] = Path(cleaned["xdg_config_home"]).expanduser()

        if "config_dir" in cleaned:
            cleaned["config_dir"] = Path(cleaned["config_dir"]).expanduser()
        elif "xdg_config_home" in cleaned:
            cleaned["config_dir"] = cleaned["xdg_config_home"] / "bhookh"

        return cleaned

    @property
    def tokens_path(self) -> Path:
        """Path to the 0600 JSON token store file."""
        return self.config_dir / "tokens.json"

    def provider_api_key(self, model_name: str | None = None) -> str | None:
        """Return the configured API key for a model's provider prefix, if set.

        Args:
            model_name: Optional ``provider:model`` override; defaults to ``self.model``.

        Returns:
            Plaintext API key string if configured for the provider, otherwise ``None``.
        """
        chosen = model_name or self.model
        provider = chosen.split(":", 1)[0] if ":" in chosen else ""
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
