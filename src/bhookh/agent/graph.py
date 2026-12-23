"""Compiled LangGraph fan-out/fan-in workflow for cross-platform food price comparison."""

from __future__ import annotations

from typing import Any, cast

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from bhookh.agent.nodes import (
    PlatformFetcherFn,
    QueryParserFn,
    create_parse_query_node,
    create_platform_node,
    synthesize_node,
)
from bhookh.agent.state import ComparatorState
from bhookh.auth.models import Platform
from bhookh.config import BhookhSettings
from bhookh.models.comparison import ComparisonResult, QueryIntent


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
    llm: BaseChatModel | None = None,
    query_parser: QueryParserFn | None = None,
    swiggy_fetcher: PlatformFetcherFn | None = None,
    zomato_fetcher: PlatformFetcherFn | None = None,
    model_name: str | None = None,
    settings: BhookhSettings | None = None,
) -> Any:
    """Build and compile the parallel fan-out/fan-in LangGraph comparator workflow.

    Topology:
    - ``START`` -> ``parse_query``
    - ``parse_query`` -> ``synthesize`` (short-circuit on ``QueryIntent.ORDER_ATTEMPT``)
    - ``parse_query`` -> parallel [``swiggy_node``, ``zomato_node``] -> ``synthesize`` -> ``END``

    Args:
        llm: Optional shared LangChain chat model instance.
        query_parser: Optional custom query parser (for testing).
        swiggy_fetcher: Optional custom Swiggy platform fetcher (for testing).
        zomato_fetcher: Optional custom Zomato platform fetcher (for testing).
        model_name: Optional model identifier string.
        settings: Optional runtime settings.

    Returns:
        Compiled LangGraph runnable.
    """
    builder: Any = cast(Any, StateGraph)(ComparatorState)
    builder.add_node(
        "parse_query",
        create_parse_query_node(
            llm=llm,
            query_parser=query_parser,
            model_name=model_name,
            settings=settings,
        ),
    )
    builder.add_node(
        "swiggy_node",
        create_platform_node(
            Platform.SWIGGY,
            llm=llm,
            fetcher=swiggy_fetcher,
            model_name=model_name,
            settings=settings,
        ),
    )
    builder.add_node(
        "zomato_node",
        create_platform_node(
            Platform.ZOMATO,
            llm=llm,
            fetcher=zomato_fetcher,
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
    swiggy_address_id: str | None = None,
    zomato_address_id: str | None = None,
    address_hint_override: str | None = None,
    model_name: str | None = None,
    settings: BhookhSettings | None = None,
    llm: BaseChatModel | None = None,
    query_parser: QueryParserFn | None = None,
    swiggy_fetcher: PlatformFetcherFn | None = None,
    zomato_fetcher: PlatformFetcherFn | None = None,
) -> ComparisonResult:
    """Execute the comparator workflow end-to-end for a single user query.

    Args:
        query: Natural-language food comparison query.
        swiggy_address_id: Optional explicit Swiggy native address ID or badge.
        zomato_address_id: Optional explicit Zomato native address ID or badge.
        address_hint_override: Optional shared free-text address hint override.
        model_name: Optional LLM model override.
        settings: Optional runtime settings.
        llm: Optional pre-built chat model.
        query_parser: Optional custom query parser (for testing).
        swiggy_fetcher: Optional custom Swiggy fetcher (for testing).
        zomato_fetcher: Optional custom Zomato fetcher (for testing).

    Returns:
        Synthesized ``ComparisonResult``.

    Raises:
        RuntimeError: If the graph completes without producing a ``ComparisonResult``.
    """
    graph = build_comparator_graph(
        llm=llm,
        query_parser=query_parser,
        swiggy_fetcher=swiggy_fetcher,
        zomato_fetcher=zomato_fetcher,
        model_name=model_name,
        settings=settings,
    )
    final_state = await graph.ainvoke(
        {
            "raw_query": query,
            "swiggy_address_id": swiggy_address_id,
            "zomato_address_id": zomato_address_id,
            "address_hint_override": address_hint_override,
        }
    )
    result = final_state.get("result")
    if not isinstance(result, ComparisonResult):
        msg = "Comparator workflow did not produce a ComparisonResult."
        raise RuntimeError(msg)
    return result
