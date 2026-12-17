"""LangGraph state schema for the parallel fan-out/fan-in price comparator workflow."""

from __future__ import annotations

from typing import Annotated, TypedDict

from bhookh.models.comparison import ComparisonResult, FoodQuery, PlatformQuote


def _merge_address_label(existing: str | None, incoming: str | None) -> str | None:
    """Merge concurrently resolved delivery address labels from parallel worker nodes.

    Args:
        existing: Previously recorded address label in state.
        incoming: Newly resolved address label from a parallel node.

    Returns:
        First non-empty address label, preferring ``existing`` when already set.
    """
    return existing or incoming


class ComparatorState(TypedDict, total=False):
    """Shared state passed between nodes in the LangGraph comparator workflow.

    Parallel worker nodes write strictly to disjoint keys (``swiggy_quote`` /
    ``swiggy_candidates`` vs ``zomato_quote`` / ``zomato_candidates``) so
    fan-out execution has zero state-merge conflicts.

    Attributes:
        raw_query: Raw natural-language query entered by the user.
        address_override: Explicit CLI ``--address`` or ``/address`` selector
            (label, building/society name, or address ID).
        parsed_query: Structured ``FoodQuery`` emitted by ``parse_query_node``.
        swiggy_quote: Primary Swiggy Food quote (specific dish / multi-item meal).
        zomato_quote: Primary Zomato quote (specific dish / multi-item meal).
        swiggy_candidates: Candidate Swiggy Food quotes (craving discovery).
        zomato_candidates: Candidate Zomato quotes (craving discovery).
        swiggy_resolved_address: Disambiguated Swiggy delivery address display name.
        zomato_resolved_address: Disambiguated Zomato delivery address display name.
        swiggy_address_clarification: Disambiguation prompt when Swiggy address hint is ambiguous.
        zomato_address_clarification: Disambiguation prompt when Zomato address hint is ambiguous.
        resolved_address_label: Backward-compatible merged delivery address display label.
        result: Final synthesized ``ComparisonResult`` emitted by ``synthesize_node``.
    """

    raw_query: str
    address_override: str | None
    parsed_query: FoodQuery | None
    swiggy_quote: PlatformQuote | None
    zomato_quote: PlatformQuote | None
    swiggy_candidates: list[PlatformQuote]
    zomato_candidates: list[PlatformQuote]
    swiggy_resolved_address: str | None
    zomato_resolved_address: str | None
    swiggy_address_clarification: str | None
    zomato_address_clarification: str | None
    resolved_address_label: Annotated[str | None, _merge_address_label]
    result: ComparisonResult | None
