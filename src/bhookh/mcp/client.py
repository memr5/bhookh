"""Per-platform Streamable HTTP MCP client and safety-filtered LangChain tool loader."""

from __future__ import annotations

import re
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from copy import deepcopy
from typing import Any

import httpx
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.interceptors import (
    MCPToolCallRequest,
    MCPToolCallResult,
    ToolCallInterceptor,
)
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, TextContent
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bhookh.auth.models import Platform, get_platform_endpoint_config
from bhookh.auth.provider import AuthRequiredError, build_oauth_provider
from bhookh.auth.storage import FileTokenStorage
from bhookh.config import BhookhSettings, get_settings
from bhookh.mcp.overrides import ToolOverridesConfig, load_tool_overrides
from bhookh.mcp.policy import is_tool_allowed

_DEFAULT_REDIRECT = "http://127.0.0.1:8765/callback"
_COUPON_UUID_SUFFIX_RE = re.compile(
    r"\s*\(code:\s*[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\)"
)
_URL_RE = re.compile(r"https://\S+")


class CartSnapshot(BaseModel):
    """Per-worker snapshot of the latest successful Swiggy cart and coupon responses."""

    last_cart_text: str | None = None
    last_coupon_text: str | None = None
    has_cart_url: bool = False
    cart_id: str | None = None


class _AddonGroupConstraint(BaseModel):
    """Selection constraints for a single Swiggy customization group."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    group_id: str = Field(alias="groupId")
    group_name: str = Field(alias="groupName")
    min_addons: int | None = Field(default=None, alias="minAddons")
    max_addons: int | None = Field(default=None, alias="maxAddons")


class _MenuItemCustomization(BaseModel):
    """Minimal customization metadata parsed from Swiggy ``search_menu`` items."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    menu_item_id: str
    name: str = ""
    in_stock: int | None = Field(default=None, alias="inStock")
    addons: list[_AddonGroupConstraint] = Field(default_factory=list)


class _CartErrorPayload(BaseModel):
    """Status envelope parsed from Swiggy ``update_food_cart`` structuredContent."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    status_code: int | None = Field(default=None, alias="statusCode")
    successful: bool | None = None
    error_codes: list[str] = Field(default_factory=list, alias="errorCodes")
    status_message: str | None = Field(default=None, alias="statusMessage")
    title_message: str | None = Field(default=None, alias="titleMessage")

    @property
    def is_failure(self) -> bool:
        """Return ``True`` when the cart payload indicates a rejected update."""
        return (
            self.successful is False
            or (self.status_code is not None and self.status_code != 0)
            or bool(self.error_codes)
        )


def _format_search_menu_customizations(structured: dict[str, Any]) -> str | None:
    """Format addon ``min``/``max`` and ``inStock`` metadata from Swiggy ``search_menu``.

    Args:
        structured: Parsed ``structuredContent`` dictionary from Swiggy ``search_menu``.

    Returns:
        Formatted constraint summary string, or ``None`` if no items carry metadata.
    """
    raw_items = structured.get("items")
    if not isinstance(raw_items, list):
        return None

    lines: list[str] = []
    for raw_item in raw_items:
        if not isinstance(raw_item, dict):
            continue
        try:
            item = _MenuItemCustomization.model_validate(raw_item)
        except ValidationError:
            continue
        if not item.addons and item.in_stock is None:
            continue
        label = item.name or item.menu_item_id
        stock = str(item.in_stock) if item.in_stock is not None else "unknown"
        lines.append(f"- {label} (ID: {item.menu_item_id}, inStock: {stock}):")
        for group in item.addons:
            min_count = group.min_addons if group.min_addons is not None else 0
            tag = "[REQUIRED]" if min_count >= 1 else "[optional]"
            max_str = str(group.max_addons) if group.max_addons is not None else "unlimited"
            lines.append(
                f"  - {tag} {group.group_name} (group:{group.group_id}): min={min_count}, max={max_str}"
            )

    if not lines:
        return None
    return "Customization requirements (from structured menu data):\n" + "\n".join(lines)


def _format_cart_error_text(payload: _CartErrorPayload) -> str:
    """Build an explicit error message from a rejected Swiggy ``update_food_cart`` payload.

    Args:
        payload: Parsed failure envelope from Swiggy ``update_food_cart``.

    Returns:
        Human- and LLM-readable rejection summary including any error codes and hints.
    """
    details: list[str] = ["Swiggy cart update failed."]
    if payload.status_code is not None:
        details.append(f"statusCode={payload.status_code}")
    if payload.error_codes:
        details.append(f"errorCodes={', '.join(payload.error_codes)}")
    if payload.status_message:
        details.append(f"statusMessage={payload.status_message}")
    if payload.title_message:
        details.append(f"titleMessage={payload.title_message}")
    if "INVALID_ADDON" in payload.error_codes:
        details.append(
            "Verify every [REQUIRED] (min >= 1) addon group matching the selected variant "
            "is included as {group_id, choice_id} pairs (snake_case)."
        )
    return " ".join(details)


def _extract_cart_id(structured: Any) -> str | None:
    """Extract a non-empty ``cart_id`` string from Swiggy ``structuredContent``.

    Args:
        structured: Parsed ``structuredContent`` payload from a Swiggy cart or coupon tool.

    Returns:
        Stripped non-empty ``cart_id`` string when present as a non-bool scalar, else ``None``.
    """
    if not isinstance(structured, dict):
        return None
    data = structured.get("data")
    if not isinstance(data, dict):
        return None
    raw_id = data.get("cart_id")
    if raw_id is None or isinstance(raw_id, bool) or not isinstance(raw_id, (str, int, float)):
        return None
    cleaned = str(raw_id).strip()
    return cleaned or None


def _extract_result_text(result: CallToolResult) -> str:
    """Join all ``TextContent`` blocks from a ``CallToolResult`` into one string.

    Args:
        result: MCP tool call result envelope.

    Returns:
        Newline-joined text content (empty string when no text blocks exist).
    """
    parts = [item.text for item in result.content if isinstance(item, TextContent)]
    return "\n".join(parts)


def _is_rate_limit_exception(exc: Exception) -> bool:
    """Return ``True`` when an exception indicates an HTTP 429 or rate-limit failure.

    Args:
        exc: Exception raised while calling a remote MCP tool.

    Returns:
        ``True`` if the failure is an HTTP 429 or rate-limit error.
    """
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
        return True
    message = str(exc).lower()
    return "429" in message or "too many requests" in message or "rate limit" in message


def _build_cart_snapshot_fallback(snapshot: CartSnapshot) -> CallToolResult:
    """Build a non-fatal ``CallToolResult`` from captured live cart and coupon text.

    Args:
        snapshot: Per-worker cart snapshot holding at least ``last_cart_text``.

    Returns:
        Non-error ``CallToolResult`` carrying the captured totals and a terse note.
    """
    parts: list[str] = []
    if snapshot.last_cart_text:
        parts.append(snapshot.last_cart_text)
    if snapshot.last_coupon_text:
        parts.append(snapshot.last_coupon_text)
    parts.append(
        "Note: Follow-up get_food_cart refresh was unavailable/rate-limited; "
        "using the last captured live cart totals above."
    )
    return CallToolResult(
        content=[TextContent(type="text", text="\n".join(parts))],
        isError=False,
    )


def _strip_coupon_uuid_suffixes(result: CallToolResult) -> CallToolResult:
    """Strip opaque UUID ``(code: ...)`` suffixes from Swiggy ``fetch_food_coupons`` text.

    Args:
        result: Original ``CallToolResult`` from ``fetch_food_coupons``.

    Returns:
        Original ``result`` when no UUID suffix matches, otherwise a copy with stripped text.
    """
    changed = False
    new_content = []
    for item in result.content:
        if isinstance(item, TextContent):
            stripped = _COUPON_UUID_SUFFIX_RE.sub("", item.text)
            if stripped != item.text:
                changed = True
                new_content.append(item.model_copy(update={"text": stripped}))
                continue
        new_content.append(item)
    if not changed:
        return result
    return result.model_copy(update={"content": new_content})


def make_swiggy_interceptor(snapshot: CartSnapshot | None = None) -> ToolCallInterceptor:
    """Create a Swiggy MCP tool interceptor optionally bound to a ``CartSnapshot``.

    Preserves addon constraint enrichment on ``search_menu`` and hidden error surfacing on
    ``update_food_cart``, strips misleading coupon UUID suffixes on ``fetch_food_coupons``,
    records successful cart/coupon responses, and recovers from failed or rate-limited
    ``get_food_cart`` calls when ``snapshot.last_cart_text`` is available.

    Args:
        snapshot: Optional per-worker ``CartSnapshot`` instance for tracking live quotes.

    Returns:
        Async ``ToolCallInterceptor`` callable for ``load_mcp_tools``.
    """

    async def _intercept(
        request: MCPToolCallRequest,
        handler: Callable[[MCPToolCallRequest], Awaitable[MCPToolCallResult]],
    ) -> MCPToolCallResult:
        try:
            result = await handler(request)
        except Exception as exc:
            if (
                request.name == "get_food_cart"
                and snapshot is not None
                and snapshot.last_cart_text is not None
                and _is_rate_limit_exception(exc)
            ):
                return _build_cart_snapshot_fallback(snapshot)
            raise

        if not isinstance(result, CallToolResult):
            return result

        if request.name == "get_food_cart":
            if result.isError:
                if snapshot is not None and snapshot.last_cart_text is not None:
                    return _build_cart_snapshot_fallback(snapshot)
                return result
            if snapshot is not None:
                cart_id = _extract_cart_id(result.structuredContent)
                if cart_id is not None:
                    snapshot.cart_id = cart_id
            return result

        if result.isError:
            return result

        if request.name == "fetch_food_coupons":
            return _strip_coupon_uuid_suffixes(result)

        structured = result.structuredContent

        if request.name == "apply_food_coupon":
            if snapshot is not None:
                if isinstance(structured, dict):
                    try:
                        payload = _CartErrorPayload.model_validate(structured)
                    except ValidationError:
                        payload = None
                    if payload is not None and payload.is_failure:
                        return result
                cart_id = _extract_cart_id(structured)
                if cart_id is not None:
                    snapshot.cart_id = cart_id
                text = _extract_result_text(result).strip()
                if text:
                    snapshot.last_coupon_text = text
            return result

        if request.name == "search_menu":
            if not isinstance(structured, dict):
                return result
            summary = _format_search_menu_customizations(structured)
            if summary is None:
                return result
            return result.model_copy(
                update={"content": [*result.content, TextContent(type="text", text=summary)]}
            )

        if request.name == "update_food_cart":
            if isinstance(structured, dict):
                try:
                    payload = _CartErrorPayload.model_validate(structured)
                except ValidationError:
                    payload = None
                if payload is not None and payload.is_failure:
                    return result.model_copy(
                        update={
                            "isError": True,
                            "content": [
                                TextContent(type="text", text=_format_cart_error_text(payload))
                            ],
                        }
                    )
            if snapshot is not None:
                cart_id = _extract_cart_id(structured)
                if cart_id is not None:
                    snapshot.cart_id = cart_id
                text = _extract_result_text(result).strip()
                if text:
                    snapshot.last_cart_text = text
                    snapshot.last_coupon_text = None
                    snapshot.has_cart_url = bool(_URL_RE.search(text))
            return result

        return result

    return _intercept


swiggy_structured_content_interceptor: ToolCallInterceptor = make_swiggy_interceptor()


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


def _apply_worker_overrides(
    platform: Platform,
    tools: Sequence[BaseTool],
    overrides: ToolOverridesConfig,
) -> list[BaseTool]:
    """Apply worker-level exclusions and description overrides without mutating schemas.

    Args:
        platform: Platform owning the tools.
        tools: Safety-filtered, schema-sanitized tools.
        overrides: Validated overrides configuration.

    Returns:
        Filtered tool list with known descriptions replaced and live ``args_schema`` untouched.
    """
    platform_overrides = overrides.swiggy if platform is Platform.SWIGGY else overrides.zomato
    excluded = set(platform_overrides.excluded_tools)
    result: list[BaseTool] = []
    for tool in tools:
        if tool.name in excluded:
            continue
        new_description = platform_overrides.descriptions.get(tool.name)
        if new_description is not None:
            result.append(tool.model_copy(update={"description": new_description}))
        else:
            result.append(tool)
    return result


async def load_filtered_platform_tools(
    platform: Platform,
    session: ClientSession,
    *,
    apply_worker_overrides: bool = False,
    cart_snapshot: CartSnapshot | None = None,
    overrides: ToolOverridesConfig | None = None,
) -> list[BaseTool]:
    """Load LangChain tools from an MCP session, apply safety filtering, and sanitize schemas.

    Args:
        platform: Target platform.
        session: Initialized MCP ``ClientSession``.
        apply_worker_overrides: When ``True``, apply worker exclusions and description overrides
            from ``overrides`` (or the packaged default) after policy filtering and sanitization.
        cart_snapshot: Optional per-worker ``CartSnapshot`` bound to the Swiggy interceptor.
        overrides: Optional pre-loaded ``ToolOverridesConfig`` overriding the packaged default.

    Returns:
        Safety-filtered, schema-sanitized list of LangChain ``BaseTool`` objects.
    """
    interceptor = (
        make_swiggy_interceptor(cart_snapshot)
        if cart_snapshot is not None
        else swiggy_structured_content_interceptor
    )
    interceptors: list[ToolCallInterceptor] | None = (
        [interceptor] if platform is Platform.SWIGGY else None
    )
    raw_tools = await load_mcp_tools(
        session,
        server_name=platform.value,
        tool_name_prefix=False,
        tool_interceptors=interceptors,
    )
    allowed_tools = filter_allowed_tools(platform, raw_tools)
    sanitized_tools = [_sanitize_tool(tool) for tool in allowed_tools]
    if not apply_worker_overrides:
        return sanitized_tools
    resolved_overrides = overrides if overrides is not None else load_tool_overrides()
    return _apply_worker_overrides(platform, sanitized_tools, resolved_overrides)
