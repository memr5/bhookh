"""LangGraph state schema for the parallel fan-out/fan-in price comparator workflow."""

from __future__ import annotations

from typing import TypedDict

from bhookh.auth.models import DeliveryLocation
from bhookh.models.comparison import ComparisonResult, FoodQuery, PlatformQuote, ResolvedAddress


class ComparatorState(TypedDict, total=False):
    """Shared state passed between nodes in the LangGraph comparator workflow.

    Parallel worker nodes write strictly to disjoint keys (``swiggy_*`` vs
    ``zomato_*``) so fan-out execution has zero state-merge conflicts.

    Attributes:
        raw_query: Raw natural-language query entered by the user.
        swiggy_address_id: Optional explicit Swiggy native address ID or badge.
        zomato_address_id: Optional explicit Zomato native address ID or badge.
        address_hint_override: Optional shared free-text address hint override
            (Web custom selector or CLI ``--address``).
        parsed_query: Structured ``FoodQuery`` emitted by ``parse_query_node``.
        swiggy_quote: Primary Swiggy Food quote (specific dish / multi-item meal).
        zomato_quote: Primary Zomato quote (specific dish / multi-item meal).
        swiggy_candidates: Candidate Swiggy Food quotes (craving discovery).
        zomato_candidates: Candidate Zomato quotes (craving discovery).
        swiggy_resolved_address: Structured resolved Swiggy delivery address metadata.
        zomato_resolved_address: Structured resolved Zomato delivery address metadata.
        swiggy_ambiguous_addresses: Ambiguous Swiggy candidate addresses, if any.
        zomato_ambiguous_addresses: Ambiguous Zomato candidate addresses, if any.
        swiggy_address_clarification: Disambiguation or stale-ID prompt for Swiggy.
        zomato_address_clarification: Disambiguation or stale-ID prompt for Zomato.
        result: Final synthesized ``ComparisonResult`` emitted by ``synthesize_node``.
    """

    raw_query: str
    swiggy_address_id: str | None
    zomato_address_id: str | None
    address_hint_override: str | None
    parsed_query: FoodQuery | None
    swiggy_quote: PlatformQuote | None
    zomato_quote: PlatformQuote | None
    swiggy_candidates: list[PlatformQuote]
    zomato_candidates: list[PlatformQuote]
    swiggy_resolved_address: ResolvedAddress | None
    zomato_resolved_address: ResolvedAddress | None
    swiggy_ambiguous_addresses: list[DeliveryLocation]
    zomato_ambiguous_addresses: list[DeliveryLocation]
    swiggy_address_clarification: str | None
    zomato_address_clarification: str | None
    result: ComparisonResult | None
