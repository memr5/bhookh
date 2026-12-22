"""Agent middleware for deterministic history compaction and stage-scoped tool exposure."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Sequence
from enum import StrEnum
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, ToolMessage

from bhookh.auth.models import Platform
from bhookh.models.comparison import QueryIntent

_DISCOVER_TOOLS = frozenset({"search_restaurants", "get_restaurants_for_keyword"})
_MENU_TOOLS = frozenset(
    {
        "search_menu",
        "get_restaurant_menu",
        "get_menu_items_listing",
        "get_restaurant_menu_by_categories",
    }
)
_CART_WRITE_TOOLS = frozenset({"update_food_cart", "create_cart"})
_COUPON_APPLY_TOOLS = frozenset({"apply_food_coupon"})

_RESTAURANT_ID_RE = re.compile(
    r"""(?:restaurant_id|res_id|id)["']?\s*[:=]\s*["']?([A-Za-z0-9_-]+)""",
)


class LookupStage(StrEnum):
    """Deterministic lookup stage derived from conversation tool-call history."""

    DISCOVER = "discover"
    MENU = "menu"
    COUPONS = "coupons"
    SYNTHESIZE = "synthesize"


_STAGE_TOOLS: dict[Platform, dict[LookupStage, frozenset[str]]] = {
    Platform.SWIGGY: {
        LookupStage.DISCOVER: frozenset({"search_restaurants"}),
        LookupStage.MENU: frozenset(
            {"search_menu", "get_restaurant_menu", "update_food_cart", "get_food_cart"}
        ),
        LookupStage.COUPONS: frozenset(
            {"fetch_food_coupons", "apply_food_coupon", "get_food_cart", "update_food_cart"}
        ),
        LookupStage.SYNTHESIZE: frozenset(),
    },
    Platform.ZOMATO: {
        LookupStage.DISCOVER: frozenset({"get_restaurants_for_keyword"}),
        LookupStage.MENU: frozenset(
            {"get_menu_items_listing", "get_restaurant_menu_by_categories", "create_cart"}
        ),
        LookupStage.COUPONS: frozenset({"create_cart"}),
        LookupStage.SYNTHESIZE: frozenset(),
    },
}


def _extract_text(content: Any) -> str:
    """Extract plain text from a LangChain message content field.

    Args:
        content: Raw message content string or structured content blocks.

    Returns:
        Concatenated plain-text representation of ``content``.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "\n".join(parts)
    return str(content)


def _extract_restaurant_id(text: str) -> str | None:
    """Extract a best-effort restaurant identifier from a search response.

    Args:
        text: Raw restaurant search response text.

    Returns:
        Matched identifier string, or ``None`` if no identifier is found.
    """
    match = _RESTAURANT_ID_RE.search(text)
    return match.group(1) if match else None


def _is_tool_failure(message: ToolMessage) -> bool:
    """Return whether a ``ToolMessage`` represents a failed tool call.

    Args:
        message: Tool response message to inspect.

    Returns:
        ``True`` if the tool message has error status.
    """
    return getattr(message, "status", None) == "error"


def _index_tool_calls(messages: Sequence[BaseMessage]) -> dict[str, str]:
    """Map ``tool_call_id`` to tool name from ``AIMessage.tool_calls``.

    Args:
        messages: Ordered conversation messages.

    Returns:
        Dictionary mapping each tool call ID to its invoked tool name.
    """
    call_names: dict[str, str] = {}
    for msg in messages:
        if isinstance(msg, AIMessage):
            for call in msg.tool_calls:
                call_id = call.get("id")
                name = call.get("name")
                if isinstance(call_id, str) and isinstance(name, str):
                    call_names[call_id] = name
    return call_names


def _resolve_tool_name(message: ToolMessage, call_names: dict[str, str]) -> str:
    """Determine the tool name associated with a ``ToolMessage``.

    Args:
        message: Tool response message.
        call_names: Mapping of ``tool_call_id`` to tool name from prior AI messages.

    Returns:
        Resolved tool name, or an empty string if unavailable.
    """
    if message.name:
        return message.name
    return call_names.get(message.tool_call_id, "")


def _has_discover_attempt(messages: Sequence[BaseMessage]) -> bool:
    """Return whether any discovery tool message already exists in history.

    Args:
        messages: Ordered conversation messages.

    Returns:
        ``True`` if at least one ``ToolMessage`` corresponds to a discovery tool.
    """
    call_names = _index_tool_calls(messages)
    return any(
        _resolve_tool_name(msg, call_names) in _DISCOVER_TOOLS
        for msg in messages
        if isinstance(msg, ToolMessage)
    )


def _summarize_progress(messages: Sequence[BaseMessage]) -> tuple[bool, bool, bool, bool, bool]:
    """Scan messages once to summarize lookup milestone flags.

    Args:
        messages: Ordered conversation messages.

    Returns:
        Tuple of ``(has_discover_success, has_menu_success, has_cart_success,
        latest_cart_failed, has_coupon_apply_success)``.
    """
    call_names = _index_tool_calls(messages)
    has_discover_success = False
    has_menu_success = False
    has_cart_success = False
    latest_cart_failed = False
    has_coupon_apply_success = False

    for msg in messages:
        if not isinstance(msg, ToolMessage):
            continue
        tool_name = _resolve_tool_name(msg, call_names)
        failed = _is_tool_failure(msg)

        if tool_name in _DISCOVER_TOOLS and not failed:
            has_discover_success = True
        elif tool_name in _MENU_TOOLS and not failed:
            has_menu_success = True
        elif tool_name in _CART_WRITE_TOOLS:
            if failed:
                latest_cart_failed = True
            else:
                has_cart_success = True
                latest_cart_failed = False
        elif tool_name in _COUPON_APPLY_TOOLS and not failed:
            has_coupon_apply_success = True

    return (
        has_discover_success,
        has_menu_success,
        has_cart_success,
        latest_cart_failed,
        has_coupon_apply_success,
    )


def detect_lookup_stage(
    platform: Platform,
    intent: QueryIntent,
    messages: Sequence[BaseMessage],
) -> LookupStage:
    """Derive the current ``LookupStage`` purely from conversation messages.

    Args:
        platform: Target food delivery platform.
        intent: Parsed user query intent.
        messages: Ordered conversation messages sent to the model.

    Returns:
        Current ``LookupStage`` for scoping exposed worker tools.
    """
    if intent is QueryIntent.CRAVING_DISCOVERY:
        return LookupStage.DISCOVER

    (
        has_discover_success,
        has_menu_success,
        has_cart_success,
        latest_cart_failed,
        has_coupon_apply_success,
    ) = _summarize_progress(messages)

    cart_ready = has_cart_success and not latest_cart_failed

    if platform is Platform.ZOMATO:
        if cart_ready:
            return LookupStage.SYNTHESIZE
        if has_discover_success or has_menu_success or latest_cart_failed:
            return LookupStage.MENU
        return LookupStage.DISCOVER

    if cart_ready and has_coupon_apply_success:
        return LookupStage.SYNTHESIZE
    if cart_ready:
        return LookupStage.COUPONS
    if has_discover_success or has_menu_success or latest_cart_failed:
        return LookupStage.MENU
    return LookupStage.DISCOVER


def compact_messages(
    messages: Sequence[AnyMessage],
    *,
    platform: Platform,
    intent: QueryIntent,
) -> list[AnyMessage]:
    """Return a shallow-copied message list with superseded tool outputs compacted.

    Never mutates input message objects, and never removes or reorders messages,
    preserving exact ``AIMessage``/``ToolMessage`` ``tool_call_id`` pairing.

    Args:
        messages: Ordered conversation messages.
        platform: Target food delivery platform.
        intent: Parsed user query intent.

    Returns:
        New list of messages with superseded ``ToolMessage.content`` values replaced
        by compact placeholder stubs.
    """
    del platform  # Reserved for future platform-specific compaction rules.
    call_names = _index_tool_calls(messages)
    _, has_menu_success, has_cart_success, latest_cart_failed, _ = _summarize_progress(messages)

    cart_ready = has_cart_success and not latest_cart_failed
    defer_discovery_and_menu = intent is QueryIntent.CRAVING_DISCOVERY

    last_coupon_success_idx = -1
    for idx, msg in enumerate(messages):
        if isinstance(msg, ToolMessage):
            tool_name = _resolve_tool_name(msg, call_names)
            if tool_name in _COUPON_APPLY_TOOLS and not _is_tool_failure(msg):
                last_coupon_success_idx = idx

    compacted: list[AnyMessage] = []
    for idx, msg in enumerate(messages):
        if not isinstance(msg, ToolMessage):
            compacted.append(msg)
            continue

        tool_name = _resolve_tool_name(msg, call_names)
        failed = _is_tool_failure(msg)
        stub: str | None = None

        if (
            not defer_discovery_and_menu
            and tool_name in _DISCOVER_TOOLS
            and not failed
            and (has_menu_success or cart_ready)
        ):
            res_id = _extract_restaurant_id(_extract_text(msg.content))
            if res_id is not None:
                stub = (
                    f"[Compacted: prior {tool_name} result superseded; "
                    f"selected restaurant id={res_id}]"
                )
            else:
                stub = f"[Compacted: prior {tool_name} result superseded]"
        elif (
            not defer_discovery_and_menu and tool_name in _MENU_TOOLS and not failed and cart_ready
        ):
            stub = f"[Compacted: prior {tool_name} result superseded after cart update succeeded]"
        elif tool_name in _COUPON_APPLY_TOOLS and failed and idx < last_coupon_success_idx:
            stub = f"[Compacted: prior failed {tool_name} attempt superseded by later success]"

        if stub is not None:
            compacted.append(msg.model_copy(update={"content": stub}))
        else:
            compacted.append(msg)

    return compacted


def _scope_tools(
    platform: Platform,
    intent: QueryIntent,
    stage: LookupStage,
    tools: Sequence[Any],
) -> list[Any]:
    """Filter live worker tools to those allowed for the current lookup stage.

    Args:
        platform: Target food delivery platform.
        intent: Parsed user query intent.
        stage: Current detected ``LookupStage``.
        tools: Live MCP tools exposed on ``ModelRequest.tools``.

    Returns:
        Stage-scoped list of tools. For ``SYNTHESIZE``, returns ``[]``.
        If a non-``SYNTHESIZE`` stage matches zero live tools, falls back to
        the full ``tools`` list to avoid deadlocking the agent.
    """
    if intent is QueryIntent.CRAVING_DISCOVERY:
        return list(tools)

    if stage is LookupStage.SYNTHESIZE:
        return []

    allowed_names = _STAGE_TOOLS[platform][stage]
    scoped = [t for t in tools if getattr(t, "name", None) in allowed_names]
    return scoped if scoped else list(tools)


class TokenReductionMiddleware(AgentMiddleware):
    """Middleware that compacts superseded tool outputs and scopes tools per stage."""

    def __init__(
        self,
        platform: Platform,
        intent: QueryIntent,
        cart_snapshot: Any | None = None,
    ) -> None:
        """Initialize the middleware for a single platform worker invocation.

        Args:
            platform: Target food delivery platform.
            intent: Parsed user query intent.
            cart_snapshot: Optional read-only snapshot object exposing ``last_cart_text``.
        """
        super().__init__()
        self.platform = platform
        self.intent = intent
        self.cart_snapshot = cart_snapshot

    async def awrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], Awaitable[ModelResponse[Any]]],
    ) -> Any:
        """Compact superseded tool messages and scope tools before each model call.

        Args:
            request: Immutable model request carrying current messages and MCP tools.
            handler: Async callback that invokes the underlying model.

        Returns:
            Model response returned by ``handler``.
        """
        stage = detect_lookup_stage(self.platform, self.intent, request.messages)
        compacted = compact_messages(
            request.messages,
            platform=self.platform,
            intent=self.intent,
        )
        scoped_tools = _scope_tools(self.platform, self.intent, stage, request.tools)
        if (
            stage is LookupStage.DISCOVER
            and self.intent is not QueryIntent.CRAVING_DISCOVERY
            and len(scoped_tools) == 1
            and not _has_discover_attempt(request.messages)
        ):
            tool_name = getattr(scoped_tools[0], "name", None)
            if isinstance(tool_name, str) and tool_name:
                return await handler(
                    request.override(
                        messages=compacted,
                        tools=scoped_tools,
                        tool_choice=tool_name,
                        response_format=None,
                    )
                )
        return await handler(request.override(messages=compacted, tools=scoped_tools))
