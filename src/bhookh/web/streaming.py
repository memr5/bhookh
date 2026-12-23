"""Adapter streaming LangGraph comparator updates as SSE progress events."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator, Callable
from typing import Any

from bhookh.agent.graph import build_comparator_graph
from bhookh.auth.models import Platform
from bhookh.models.comparison import ComparisonResult, PlatformQuote
from bhookh.web.models import CompareProgressEvent, CompareRequest, ProgressStage

GraphBuilderFn = Callable[[], Any]

_BEARER_TOKEN_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-~+/=]+", re.IGNORECASE)
_API_KEY_RE = re.compile(r"\b(AIza[0-9A-Za-z\-_]{12,}|sk-[0-9A-Za-z\-_]{12,})\b")


def sanitize_error_message(message: str) -> str:
    """Redact potential bearer tokens or API keys from error messages.

    Args:
        message: Raw exception message string.

    Returns:
        Sanitized single-line message safe to emit in SSE error frames.
    """
    cleaned = _BEARER_TOKEN_RE.sub(r"\1[redacted]", message)
    cleaned = _API_KEY_RE.sub("[redacted]", cleaned)
    return " ".join(cleaned.split())[:240]


def compose_effective_query(request: CompareRequest) -> str:
    """Combine prior clarification context, query, and filter chips into one prompt.

    Args:
        request: Validated ``CompareRequest`` from the HTTP client.

    Returns:
        Unified natural-language query string passed to ``build_comparator_graph``.
    """
    parts: list[str] = []
    if request.prior_context:
        parts.append(request.prior_context)
    parts.append(request.query)

    constraints: list[str] = []
    if request.filters.dietary == "veg":
        constraints.append("veg only")
    elif request.filters.dietary == "non_veg":
        constraints.append("non-veg")
    if request.filters.max_budget_inr is not None:
        constraints.append(f"under ₹{request.filters.max_budget_inr}")
    if request.filters.fast_delivery:
        constraints.append("fast delivery")

    base = " ".join(parts).strip()
    if not constraints:
        return base
    return f"{base} ({', '.join(constraints)})"


def _event_for_node_update(
    node_name: str,
    node_output: Any,
) -> CompareProgressEvent | None:
    """Map a single LangGraph node update into a ``CompareProgressEvent``.

    Args:
        node_name: Name of the node that just completed.
        node_output: State delta dict emitted by the node.

    Returns:
        A ``CompareProgressEvent`` for known nodes, or ``None`` if ignored.
    """
    output_dict = node_output if isinstance(node_output, dict) else {}

    if node_name == "parse_query":
        return CompareProgressEvent(
            event="progress",
            stage=ProgressStage.PARSING,
            message="Understanding your craving and filters…",
        )

    if node_name == "swiggy_node":
        quote = output_dict.get("swiggy_quote")
        status = quote.status if isinstance(quote, PlatformQuote) else None
        return CompareProgressEvent(
            event="progress",
            stage=ProgressStage.CHECKING_SWIGGY,
            message="Checking Swiggy Food prices and coupons…",
            platform=Platform.SWIGGY,
            platform_status=status,
        )

    if node_name == "zomato_node":
        quote = output_dict.get("zomato_quote")
        status = quote.status if isinstance(quote, PlatformQuote) else None
        return CompareProgressEvent(
            event="progress",
            stage=ProgressStage.CHECKING_ZOMATO,
            message="Checking Zomato prices and coupons…",
            platform=Platform.ZOMATO,
            platform_status=status,
        )

    if node_name == "synthesize":
        return CompareProgressEvent(
            event="progress",
            stage=ProgressStage.SYNTHESIZING,
            message="Comparing landed totals and variant matches…",
        )

    return None


async def stream_comparison(
    request: CompareRequest,
    *,
    graph_builder: GraphBuilderFn | None = None,
    model_name: str | None = None,
) -> AsyncIterator[CompareProgressEvent]:
    """Run the comparator workflow and yield SSE progress, result, or error events.

    Args:
        request: Validated comparison request.
        graph_builder: Optional zero-arg callable returning a compiled LangGraph runnable.
        model_name: Optional LLM model override when using the default graph builder.

    Yields:
        Ordered ``CompareProgressEvent`` instances ending in ``result`` or ``error``.
    """
    effective_query = compose_effective_query(request)
    initial_state: dict[str, Any] = {
        "raw_query": effective_query,
        "swiggy_address_id": request.addresses.swiggy,
        "zomato_address_id": request.addresses.zomato,
        "address_hint_override": request.address_hint,
    }
    builder = graph_builder or (lambda: build_comparator_graph(model_name=model_name))

    final_result: ComparisonResult | None = None
    try:
        graph = builder()
        async for chunk in graph.astream(initial_state, stream_mode="updates"):
            if not isinstance(chunk, dict):
                continue
            for node_name, node_output in chunk.items():
                if node_name == "synthesize" and isinstance(node_output, dict):
                    candidate = node_output.get("result")
                    if isinstance(candidate, ComparisonResult):
                        final_result = candidate
                event = _event_for_node_update(node_name, node_output)
                if event is not None:
                    yield event
    # Streaming boundary: convert unexpected workflow/LLM/MCP errors into a sanitized
    # retryable SSE error event without leaking credentials or breaking the stream contract.
    except Exception as exc:
        yield CompareProgressEvent(
            event="error",
            stage=ProgressStage.ERROR,
            message=f"Comparison failed: {sanitize_error_message(str(exc))}",
            retryable=True,
        )
        return

    if final_result is None:
        yield CompareProgressEvent(
            event="error",
            stage=ProgressStage.ERROR,
            message="Comparison failed: workflow completed without a result.",
            retryable=True,
        )
        return

    yield CompareProgressEvent(
        event="result",
        stage=ProgressStage.COMPLETED,
        message="Comparison ready.",
        result=final_result,
        retryable=False,
    )
