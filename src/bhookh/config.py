"""Environment and endpoint configuration for bhookh."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL = "google_genai:gemini-2.5-flash"
DEFAULT_SWIGGY_MCP_URL = "https://mcp.swiggy.com/food"
DEFAULT_ZOMATO_MCP_URL = "https://mcp-server.zomato.com/mcp"
DEFAULT_MCP_SCOPES: tuple[str, ...] = ("mcp:tools",)


@dataclass(frozen=True, slots=True)
class BhookhSettings:
    """Resolved runtime configuration for the bhookh CLI.

    Attributes:
        config_dir: Directory storing local configuration and OAuth tokens.
        tokens_path: Path to the 0600 JSON token store file.
        model: LangChain ``init_chat_model`` identifier.
        swiggy_mcp_url: Streamable HTTP endpoint for Swiggy Food MCP.
        zomato_mcp_url: Streamable HTTP endpoint for Zomato MCP.
        zomato_redirect_uri: Optional whitelisted OAuth redirect URI override for Zomato.
    """

    config_dir: Path
    tokens_path: Path
    model: str
    swiggy_mcp_url: str
    zomato_mcp_url: str
    zomato_redirect_uri: str | None


def resolve_config_dir() -> Path:
    """Resolve the configuration directory from environment variables.

    Precedence:
    1. ``BHOOKH_CONFIG_DIR``
    2. ``$XDG_CONFIG_HOME/bhookh``
    3. ``~/.config/bhookh``

    Returns:
        Resolved configuration directory path.
    """
    if env_dir := os.environ.get("BHOOKH_CONFIG_DIR", "").strip():
        return Path(env_dir).expanduser()
    if xdg_home := os.environ.get("XDG_CONFIG_HOME", "").strip():
        return Path(xdg_home).expanduser() / "bhookh"
    return Path.home() / ".config" / "bhookh"


def get_settings() -> BhookhSettings:
    """Load current runtime settings from environment variables.

    Returns:
        A populated ``BhookhSettings`` instance.
    """
    config_dir = resolve_config_dir()
    model = os.environ.get("BHOOKH_MODEL", "").strip() or DEFAULT_MODEL
    swiggy_url = os.environ.get("BHOOKH_SWIGGY_MCP_URL", "").strip() or DEFAULT_SWIGGY_MCP_URL
    zomato_url = os.environ.get("BHOOKH_ZOMATO_MCP_URL", "").strip() or DEFAULT_ZOMATO_MCP_URL
    zomato_redirect = os.environ.get("BHOOKH_ZOMATO_REDIRECT_URI", "").strip() or None
    return BhookhSettings(
        config_dir=config_dir,
        tokens_path=config_dir / "tokens.json",
        model=model,
        swiggy_mcp_url=swiggy_url,
        zomato_mcp_url=zomato_url,
        zomato_redirect_uri=zomato_redirect,
    )
