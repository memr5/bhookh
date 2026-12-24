"""Compiled LangGraph fan-out/fan-in workflow for cross-platform food price comparison."""

from __future__ import annotations

from typing import Any, cast

from langgraph.graph import END, START, StateGraph

from bhookh.agent.nodes import (
    create_parse_query_node,
    create_platform_node,
    synthesize_node,
)
from bhookh.agent.state import ComparatorState
from bhookh.auth.models import Platform
from bhookh.config import BhookhSettings
from bhookh.models.comparison import ComparisonResult, QueryIntent
from bhookh.observability.tracing import ComparisonEntrypoint, comparison_tracing_context


def _route_after_parse(state: ComparatorState) -> list[str]:
    """Route order-placement attempts directly to synthesis; fan out all other queries.

    Args:
        state: Current graph state after ``parse_query_node``.

    Returns:
        Next node name(s) to execute in parallel.
    """
    parsed = state.get("parsed_query")
    if parsed is not None and parsed.intent is QueryIntent.ORDER_ATTEMPT:
        return ["synthesize"]
    return ["swiggy_node", "zomato_node"]


def build_comparator_graph(
    *,
    model_name: str,
    settings: BhookhSettings,
) -> Any:
    """Build and compile the parallel fan-out/fan-in LangGraph comparator workflow.

    Topology:
    - ``START`` -> ``parse_query``
    - ``parse_query`` -> ``synthesize`` (short-circuit on ``QueryIntent.ORDER_ATTEMPT``)
    - ``parse_query`` -> parallel [``swiggy_node``, ``zomato_node``] -> ``synthesize`` -> ``END``

    Args:
        model_name: Model identifier string.
        settings: Runtime settings.

    Returns:
        Compiled LangGraph runnable.
    """
    builder: Any = cast(Any, StateGraph)(ComparatorState)
    builder.add_node(
        "parse_query",
        create_parse_query_node(
            model_name=model_name,
            settings=settings,
        ),
    )
    builder.add_node(
        "swiggy_node",
        create_platform_node(
            Platform.SWIGGY,
            model_name=model_name,
            settings=settings,
        ),
    )
    builder.add_node(
        "zomato_node",
        create_platform_node(
            Platform.ZOMATO,
            model_name=model_name,
            settings=settings,
        ),
    )
    builder.add_node("synthesize", synthesize_node)

    builder.add_edge(START, "parse_query")
    builder.add_conditional_edges(
        "parse_query",
        _route_after_parse,
        ["swiggy_node", "zomato_node", "synthesize"],
    )
    builder.add_edge("swiggy_node", "synthesize")
    builder.add_edge("zomato_node", "synthesize")
    builder.add_edge("synthesize", END)

    return builder.compile()


async def run_comparison(
    query: str,
    *,
    swiggy_address_id: str | None,
    zomato_address_id: str | None,
    address_hint_override: str | None,
    model_name: str,
    settings: BhookhSettings,
    entrypoint: ComparisonEntrypoint,
    thread_id: str | None,
) -> ComparisonResult:
    """Execute the comparator workflow end-to-end for a single user query.

    Args:
        query: Natural-language food comparison query.
        swiggy_address_id: Optional explicit Swiggy native address ID or badge.
        zomato_address_id: Optional explicit Zomato native address ID or badge.
        address_hint_override: Optional shared free-text address hint override.
        model_name: LLM model identifier string.
        settings: Runtime settings.
        entrypoint: Origin entrypoint (``"cli"``, ``"chat"``, or ``"web"``).
        thread_id: Optional session/thread correlation ID (``None`` generates a fresh UUIDv7).

    Returns:
        Synthesized ``ComparisonResult``.

    Raises:
        RuntimeError: If the graph completes without producing a ``ComparisonResult``.
    """
    graph = build_comparator_graph(
        model_name=model_name,
        settings=settings,
    )
    has_address_override = bool(swiggy_address_id or zomato_address_id or address_hint_override)
    with comparison_tracing_context(
        settings=settings,
        entrypoint=entrypoint,
        model_name=model_name,
        has_address_override=has_address_override,
        thread_id=thread_id,
    ) as handle:
        final_state = await graph.ainvoke(
            {
                "raw_query": query,
                "swiggy_address_id": swiggy_address_id,
                "zomato_address_id": zomato_address_id,
                "address_hint_override": address_hint_override,
            },
            config=handle.run_config,
        )
        result = final_state.get("result")
        if not isinstance(result, ComparisonResult):
            msg = "Comparator workflow did not produce a ComparisonResult."
            raise RuntimeError(msg)
        handle.record_outcome(result)
        return result
