"""Adapter streaming LangGraph comparator updates as SSE progress events."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any

from bhookh.agent.graph import build_comparator_graph
from bhookh.auth.models import Platform
from bhookh.config import BhookhSettings
from bhookh.models.comparison import ComparisonResult, PlatformQuote
from bhookh.observability.anonymizer import redact_text
from bhookh.observability.tracing import comparison_tracing_context
from bhookh.web.models import CompareProgressEvent, CompareRequest, ProgressStage

_BEARER_TOKEN_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-~+/=]+", re.IGNORECASE)
_API_KEY_RE = re.compile(
    r"\b(AIza[0-9A-Za-z\-_]{12,}|sk-[0-9A-Za-z\-_]{12,}|"
    r"lsv2_[0-9A-Za-z\-_]{12,}|ls__[0-9A-Za-z\-_]{12,})\b"
)


def sanitize_error_message(message: str) -> str:
    """Redact secrets, OAuth codes, bearer tokens, API keys, and PII from error messages.

    Args:
        message: Raw exception message string.

    Returns:
        Sanitized single-line message safe to emit in SSE error frames.
    """
    cleaned = redact_text(message)
    cleaned = _BEARER_TOKEN_RE.sub(r"\1[redacted]", cleaned)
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
    model_name: str,
    settings: BhookhSettings,
) -> AsyncIterator[CompareProgressEvent]:
    """Run the comparator workflow and yield SSE progress, result, or error events.

    Args:
        request: Validated comparison request.
        model_name: LLM model identifier forwarded to the graph builder.
        settings: Application settings forwarded to the graph builder.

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

    has_address_override = bool(
        request.addresses.swiggy or request.addresses.zomato or request.address_hint
    )
    final_result: ComparisonResult | None = None
    trace_id: str | None = None

    with comparison_tracing_context(
        settings=settings,
        entrypoint="web",
        model_name=model_name,
        thread_id=request.session_id,
        has_address_override=has_address_override,
    ) as handle:
        try:
            graph = build_comparator_graph(model_name=model_name, settings=settings)
            async for chunk in graph.astream(
                initial_state,
                config=handle.run_config,
                stream_mode="updates",
            ):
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
            error_message = f"Comparison failed: {sanitize_error_message(str(exc))}"
            handle.record_error(error_message)
            yield CompareProgressEvent(
                event="error",
                stage=ProgressStage.ERROR,
                message=error_message,
                retryable=True,
            )
            return

        if final_result is None:
            missing_message = "Comparison failed: workflow completed without a result."
            handle.record_error(missing_message)
            yield CompareProgressEvent(
                event="error",
                stage=ProgressStage.ERROR,
                message=missing_message,
                retryable=True,
            )
            return

        handle.record_outcome(final_result)
        trace_id = handle.trace_id

    yield CompareProgressEvent(
        event="result",
        stage=ProgressStage.COMPLETED,
        message="Comparison ready.",
        result=final_result,
        trace_id=trace_id,
        retryable=False,
    )
