"""Environment and endpoint configuration for bhookh."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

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


def load_env(dotenv_path: Path | None = None) -> Path | None:
    """Load environment variables from a ``.env`` file without overriding shell values.

    When ``dotenv_path`` is omitted, searches upward from the current working directory
    for a ``.env`` file. Missing files are ignored silently. Unreadable files emit a
    sanitized warning to ``stderr`` without exposing file contents.

    Args:
        dotenv_path: Optional explicit path to a ``.env`` file.

    Returns:
        The resolved path of the loaded ``.env`` file, or ``None`` if no file was loaded.
    """
    if dotenv_path is not None:
        resolved = dotenv_path.expanduser()
        if not resolved.is_file():
            return None
    else:
        found = find_dotenv(usecwd=True)
        if not found:
            return None
        resolved = Path(found)

    try:
        load_dotenv(dotenv_path=resolved, override=False)
    except OSError as exc:
        print(
            f"Warning: could not read {resolved.name}: {exc.strerror or exc}",
            file=sys.stderr,
        )
        return None
    return resolved


def resolve_config_dir() -> Path:
    """Resolve the configuration directory from environment variables.

    Precedence:
    1. ``CONFIG_DIR``
    2. ``$XDG_CONFIG_HOME/bhookh``
    3. ``~/.config/bhookh``

    Returns:
        Resolved configuration directory path.
    """
    if env_dir := os.environ.get("CONFIG_DIR", "").strip():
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
    model = os.environ.get("MODEL", "").strip() or DEFAULT_MODEL
    swiggy_url = os.environ.get("SWIGGY_MCP_URL", "").strip() or DEFAULT_SWIGGY_MCP_URL
    zomato_url = os.environ.get("ZOMATO_MCP_URL", "").strip() or DEFAULT_ZOMATO_MCP_URL
    zomato_redirect = os.environ.get("ZOMATO_REDIRECT_URI", "").strip() or None
    return BhookhSettings(
        config_dir=config_dir,
        tokens_path=config_dir / "tokens.json",
        model=model,
        swiggy_mcp_url=swiggy_url,
        zomato_mcp_url=zomato_url,
        zomato_redirect_uri=zomato_redirect,
    )
