"""Validated loader for packaged per-platform MCP worker tool overrides."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator

_DEFAULT_OVERRIDES_PATH = Path(__file__).with_name("tool_overrides.json")


class PlatformToolOverrides(BaseModel):
    """Worker-level tool exclusions and concise description overrides for one platform."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    excluded_tools: tuple[str, ...] = ()
    descriptions: dict[str, str] = {}

    @field_validator("excluded_tools")
    @classmethod
    def _validate_excluded_tools(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        """Strip whitespace and reject empty tool names in ``excluded_tools``.

        Args:
            values: Raw tuple of excluded tool names.

        Returns:
            Tuple of stripped, non-empty tool names.

        Raises:
            ValueError: If any entry is blank after stripping.
        """
        cleaned: list[str] = []
        for raw in values:
            stripped = raw.strip()
            if not stripped:
                msg = "excluded_tools entries must be non-empty strings."
                raise ValueError(msg)
            cleaned.append(stripped)
        return tuple(cleaned)

    @field_validator("descriptions")
    @classmethod
    def _validate_descriptions(cls, mapping: dict[str, str]) -> dict[str, str]:
        """Strip whitespace and reject blank keys or values in ``descriptions``.

        Args:
            mapping: Raw mapping of tool name to concise description.

        Returns:
            Dictionary with stripped, non-empty keys and values.

        Raises:
            ValueError: If any key or description value is blank after stripping.
        """
        cleaned: dict[str, str] = {}
        for raw_key, raw_desc in mapping.items():
            key = raw_key.strip()
            desc = raw_desc.strip()
            if not key:
                msg = "descriptions keys must be non-empty tool names."
                raise ValueError(msg)
            if not desc:
                msg = f"descriptions value for '{key}' must be non-empty."
                raise ValueError(msg)
            cleaned[key] = desc
        return cleaned


class ToolOverridesConfig(BaseModel):
    """Top-level configuration parsed from ``tool_overrides.json``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    swiggy: PlatformToolOverrides = PlatformToolOverrides()
    zomato: PlatformToolOverrides = PlatformToolOverrides()


def _read_overrides_file(path: Path) -> ToolOverridesConfig:
    """Read, parse, and validate a tool overrides JSON file.

    Args:
        path: Filesystem path to the overrides JSON file.

    Returns:
        Validated ``ToolOverridesConfig`` instance.
    """
    raw_text = path.read_text(encoding="utf-8")
    parsed = json.loads(raw_text)
    return ToolOverridesConfig.model_validate(parsed)


@cache
def _load_default_tool_overrides() -> ToolOverridesConfig:
    """Load and cache the packaged default ``tool_overrides.json`` configuration.

    Returns:
        Cached ``ToolOverridesConfig`` loaded from the package directory.
    """
    return _read_overrides_file(_DEFAULT_OVERRIDES_PATH)


def load_tool_overrides(path: Path | None = None) -> ToolOverridesConfig:
    """Load per-platform MCP worker tool overrides from JSON.

    Uses the packaged ``tool_overrides.json`` with caching when ``path`` is ``None``.
    Passing an explicit ``path`` bypasses the cache.

    Args:
        path: Optional explicit path to an overrides JSON file.

    Returns:
        Validated ``ToolOverridesConfig`` instance.
    """
    if path is None:
        return _load_default_tool_overrides()
    return _read_overrides_file(path)
