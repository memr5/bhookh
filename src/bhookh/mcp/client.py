"""Per-platform Streamable HTTP MCP client and safety-filtered LangChain tool loader."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from copy import deepcopy
from typing import Any

import httpx
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from bhookh.auth.models import Platform, get_platform_endpoint_config
from bhookh.auth.provider import AuthRequiredError, build_oauth_provider
from bhookh.auth.storage import FileTokenStorage
from bhookh.config import BhookhSettings, get_settings
from bhookh.mcp.policy import is_tool_allowed

_DEFAULT_REDIRECT = "http://127.0.0.1:8765/callback"


@asynccontextmanager
async def open_platform_mcp_session(
    platform: Platform,
    settings: BhookhSettings | None = None,
    timeout_seconds: float = 30.0,
) -> AsyncGenerator[ClientSession]:
    """Open an authenticated, non-interactive Streamable HTTP MCP session for a platform.

    Args:
        platform: Target food delivery platform (Swiggy Food or Zomato).
        settings: Optional pre-loaded runtime settings.
        timeout_seconds: HTTP request timeout in seconds.

    Yields:
        Initialized ``ClientSession`` connected to the platform's remote MCP server.

    Raises:
        AuthRequiredError: If no stored token exists or the session requires re-authentication.
    """
    resolved = settings or get_settings()
    config = get_platform_endpoint_config(platform, settings=resolved)
    storage = FileTokenStorage(
        platform=platform,
        server_url=str(config.mcp_url),
        tokens_path=resolved.tokens_path,
    )
    record = await storage.get_record()
    if record is None or record.tokens is None:
        msg = f"Not authenticated with {platform.value}. Run 'bhookh auth login {platform.value}'."
        raise AuthRequiredError(msg)

    provider = build_oauth_provider(
        platform=platform,
        endpoint_config=config,
        storage=storage,
        redirect_uri=record.redirect_uri_used or _DEFAULT_REDIRECT,
        open_browser=False,
        interactive=False,
    )

    async with (
        httpx.AsyncClient(
            auth=provider,
            timeout=httpx.Timeout(timeout_seconds, read=120.0),
        ) as http_client,
        streamable_http_client(
            str(config.mcp_url),
            http_client=http_client,
        ) as (read_stream, write_stream, _),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        yield session


def _is_numeric_non_bool(value: Any) -> bool:
    """Check whether a JSON value is an int or float (excluding booleans).

    Args:
        value: Arbitrary JSON schema enum member.

    Returns:
        ``True`` if ``value`` is an ``int`` or ``float`` and not a ``bool``.
    """
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_required_only_combiner(branches: Any) -> bool:
    """Check whether an ``anyOf``/``oneOf`` list contains only ``{"required": ...}`` branches.

    Args:
        branches: Candidate ``anyOf`` or ``oneOf`` value from a JSON schema node.

    Returns:
        ``True`` if ``branches`` is a non-empty list of dicts whose only key is ``"required"``.
    """
    return (
        isinstance(branches, list)
        and bool(branches)
        and all(
            isinstance(branch, dict) and set(branch.keys()) == {"required"} for branch in branches
        )
    )


def _sanitize_schema_node(node: Any) -> None:
    """Recursively sanitize a copied JSON schema node in place.

    Args:
        node: Mutable JSON schema node (dict, list, or primitive).
    """
    if isinstance(node, list):
        for item in node:
            _sanitize_schema_node(item)
        return

    if not isinstance(node, dict):
        return

    enum_values = node.get("enum")
    if isinstance(enum_values, list) and any(not isinstance(v, str) for v in enum_values):
        del node["enum"]
        if enum_values:
            allowed_csv = ", ".join(str(v) for v in enum_values)
            description = node.get("description")
            if isinstance(description, str) and description.strip():
                if "allowed values:" not in description.lower():
                    node["description"] = f"{description.rstrip()} (Allowed values: {allowed_csv})"
            else:
                node["description"] = f"(Allowed values: {allowed_csv})"

            if all(_is_numeric_non_bool(v) for v in enum_values):
                numeric_values: list[int | float] = list(enum_values)
                node.setdefault("minimum", min(numeric_values))
                node.setdefault("maximum", max(numeric_values))

    node.pop("additionalProperties", None)

    for combiner in ("anyOf", "oneOf"):
        if combiner in node and _is_required_only_combiner(node[combiner]):
            del node[combiner]

    for key, value in node.items():
        if key == "properties" and isinstance(value, dict):
            for prop_schema in value.values():
                _sanitize_schema_node(prop_schema)
        else:
            _sanitize_schema_node(value)


def sanitize_tool_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Sanitize an MCP tool JSON schema for strict OpenAPI 3.0 / Google GenAI validators.

    Performs a non-mutating deep copy, strips non-string ``enum`` lists while preserving
    numeric/boolean ``"type"`` (adding ``minimum``/``maximum`` for numeric non-bool enums
    and appending ``(Allowed values: ...)`` to ``"description"`` when absent), removes
    unsupported ``additionalProperties`` keywords, and removes required-only
    ``anyOf``/``oneOf`` blocks.

    Args:
        schema: Original JSON Schema dictionary for an MCP tool.

    Returns:
        Sanitized deep copy of ``schema`` compatible with Google GenAI tool binding.
    """
    sanitized = deepcopy(schema)
    _sanitize_schema_node(sanitized)
    return sanitized


def _sanitize_tool(tool: BaseTool) -> BaseTool:
    """Return a copy of a LangChain tool with its dict ``args_schema`` sanitized.

    Args:
        tool: LangChain ``BaseTool`` loaded from an MCP server.

    Returns:
        Tool with sanitized ``args_schema`` (or unchanged if ``args_schema`` is not a dict).
    """
    if isinstance(tool.args_schema, dict):
        return tool.model_copy(update={"args_schema": sanitize_tool_json_schema(tool.args_schema)})
    return tool


def filter_allowed_tools(platform: Platform, tools: Sequence[BaseTool]) -> list[BaseTool]:
    """Strip all blocked order, payment, checkout, and address-mutation tools.

    Args:
        platform: Platform that owns the tools.
        tools: Raw list of LangChain tools loaded from the MCP session.

    Returns:
        Filtered list containing only tools allowed by ``is_tool_allowed``.
    """
    return [tool for tool in tools if is_tool_allowed(platform, tool.name)]


async def load_filtered_platform_tools(
    platform: Platform,
    session: ClientSession,
) -> list[BaseTool]:
    """Load LangChain tools from an MCP session, apply safety filtering, and sanitize schemas.

    Args:
        platform: Target platform.
        session: Initialized MCP ``ClientSession``.

    Returns:
        Safety-filtered, schema-sanitized list of LangChain ``BaseTool`` objects.
    """
    raw_tools = await load_mcp_tools(
        session,
        server_name=platform.value,
        tool_name_prefix=False,
    )
    allowed_tools = filter_allowed_tools(platform, raw_tools)
    return [_sanitize_tool(tool) for tool in allowed_tools]
