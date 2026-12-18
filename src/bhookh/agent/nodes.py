"""LangGraph nodes for parsing queries, querying Swiggy & Zomato MCPs, and synthesizing results."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import httpx
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from mcp import ClientSession
from pydantic import BaseModel, Field

from bhookh.auth.models import Platform
from bhookh.auth.provider import AuthRequiredError
from bhookh.config import BhookhSettings, get_settings
from bhookh.mcp.addresses import fetch_saved_addresses, resolve_delivery_location
from bhookh.mcp.client import load_filtered_platform_tools, open_platform_mcp_session
from bhookh.models.comparison import (
    DEFAULT_DISCLAIMER,
    ComparisonResult,
    DeliveryLocation,
    FoodQuery,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryIntent,
    RestaurantComparison,
    compute_winner_and_savings,
    detect_variant_mismatches,
)

READ_ONLY_REFUSAL_MESSAGE = (
    "bhookh Phase 1 is strictly read-only and cannot place orders, initiate payments, or "
    "submit checkouts on Swiggy or Zomato. You can compare landed prices here, and any "
    "compared items are left in your app cart so you can complete checkout manually."
)

_ORDER_ATTEMPT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(place|confirm|submit|complete|checkout|pay\s+for)\b.*\border\b", re.IGNORECASE),
    re.compile(
        r"\border\b.*\b(now|for\s+me|right\s+now|immediately|on\s+(swiggy|zomato))\b", re.IGNORECASE
    ),
    re.compile(r"^\s*(order|buy|checkout|pay)\s+", re.IGNORECASE),
)

_PARSE_SYSTEM_PROMPT = """\
You are the query parser for bhookh, a read-only cross-platform food price comparator for
Swiggy Food and Zomato in India.

Classify the user's natural-language input into a structured FoodQuery:
- intent:
  - "order_attempt": if the user asks to place an order, buy, pay, or check out now.
  - "multi_item_meal": if the user requests 2 or more distinct items (or explicit multi-item quantities)
    from a restaurant.
  - "specific_dish": if the user names a specific restaurant and/or a single specific dish.
  - "craving_discovery": if the user describes a general craving, cuisine, dietary preference,
    or budget without naming a specific restaurant.
- Extract restaurant_name (if named), items (with quantity and variant_hint like Half/Full/Boneless),
  constraints (max_budget_inr, dietary: veg/non_veg/any, cuisine, fast_delivery), and address_hint
  (label like "Home"/"Work" or building/society name like "Prestige Shantiniketan") if mentioned.
"""

_PLATFORM_WORKER_SYSTEM_PROMPT = """\
You are a read-only food delivery price-lookup worker for {platform_name}.
Your job is to find the exact live landed cost for the user's request using the provided MCP tools.

Strict Rules:
1. NEVER attempt to place an order, check out, or initiate payment (those tools are blocked).
2. Use the pre-resolved delivery address from `selected_address` ('{address_label}'). Pass
   `selected_address.address_id` directly as `addressId` (Swiggy Food) or `address_id` (Zomato)
   on search, menu, and cart tool calls instead of redundantly calling `get_addresses`.
3. Search for the requested restaurant/dish(es). For specific dishes or multi-item meals:
   - Flush/update the cart with the exact requested items and quantities.
   - Fetch available coupons and apply the single best eligible coupon (excluding bank/card/UPI-only offers).
   - Read the live cart breakdown (item subtotal, packaging, delivery fee, surge fee, platform fee, GST/taxes,
     applied coupon discount, and final payable total in INR).
   - If the cart tools return a direct cart or checkout URL/deep link, record it verbatim in `cart_url`.
     NEVER invent, guess, or fabricate a URL; if no URL is returned by the tools, set `cart_url` to `null`.
   - Leave the compared items in the cart so the user can check out manually later.
   - If an item is out of stock or missing, record its name in `missing_items`.
4. For craving discovery, find up to 3 top matching restaurant/dish options respecting budget, dietary,
   cuisine, and fast-delivery constraints, computing live landed cost via cart where possible.
5. Report accurate restaurant rating, distance, ETA, portion/variant labels, and any unavailable status
   (`not_listed`, `closed`, `out_of_stock`, `platform_error`) with a clear `status_reason`.
"""


class PlatformWorkerOutput(BaseModel):
    """Structured response produced by a platform tool-calling worker.

    Attributes:
        resolved_address_label: Disambiguated saved delivery address display name used during lookup.
        address_clarification: Optional disambiguation prompt when ``address_hint`` matched 2+ addresses.
        primary_quote: Primary platform quote for specific-dish or multi-item queries.
        candidates: Candidate quotes for craving-discovery queries.
    """

    resolved_address_label: str | None = None
    address_clarification: str | None = None
    primary_quote: PlatformQuote | None = None
    candidates: list[PlatformQuote] = Field(default_factory=list)


QueryParserFn = Callable[[str], Awaitable[FoodQuery]]
PlatformFetcherFn = Callable[
    [Platform, FoodQuery, str | None],
    Awaitable[PlatformWorkerOutput],
]


def is_explicit_order_attempt(raw_query: str) -> bool:
    """Deterministically detect explicit order-placement requests (FR-010).

    Args:
        raw_query: Raw user input string.

    Returns:
        ``True`` if the text explicitly asks to place/pay/checkout an order.
    """
    return any(pattern.search(raw_query) for pattern in _ORDER_ATTEMPT_PATTERNS)


def select_delivery_location(
    locations: list[DeliveryLocation],
    address_hint: str | None = None,
) -> tuple[DeliveryLocation | None, str | None]:
    """Select the target saved delivery address from a platform's saved address list.

    Delegates to :func:`bhookh.mcp.addresses.resolve_delivery_location` so address ID,
    building/society name, display name, and label precedence plus ambiguity detection
    stay consistent across the application.

    Args:
        locations: Saved addresses retrieved from the platform.
        address_hint: Optional label, building/society name, street substring, or address ID.

    Returns:
        Tuple of ``(selected_location, warning_message)``.
    """
    selection = resolve_delivery_location(locations, address_hint)
    return selection.selected, selection.warning


async def _fetch_saved_locations(
    platform: Platform,
    session: ClientSession,
) -> list[DeliveryLocation]:
    """Fetch saved delivery addresses from an active MCP session.

    Args:
        platform: Target platform.
        session: Active MCP ``ClientSession``.

    Returns:
        List of ``DeliveryLocation`` objects (empty if none found).
    """
    fetch_result = await fetch_saved_addresses(platform, session)
    return fetch_result.locations


def _normalize_restaurant_key(name: str | None) -> str:
    """Normalize a restaurant name for cross-platform pairing.

    Args:
        name: Raw restaurant name (possibly with branch suffix).

    Returns:
        Normalized alphanumeric key.
    """
    if not name:
        return ""
    base = re.split(r"[-\u2013|(,]", name, maxsplit=1)[0]
    return re.sub(r"[^a-z0-9]+", " ", base.lower()).strip()


def _unwrap_exception_leaves(exc: BaseException) -> list[BaseException]:
    """Recursively flatten a ``BaseExceptionGroup`` into its leaf exceptions.

    Args:
        exc: Raised exception or exception group.

    Returns:
        Flat list of leaf exceptions in traversal order.
    """
    if isinstance(exc, BaseExceptionGroup):
        leaves: list[BaseException] = []
        for sub in exc.exceptions:
            leaves.extend(_unwrap_exception_leaves(sub))
        return leaves
    return [exc]


def _classify_platform_exception(platform: Platform, exc: BaseException) -> PlatformQuote:
    """Classify a platform worker exception into a safe ``PlatformQuote``.

    Args:
        platform: Platform where the error occurred.
        exc: Raised exception or exception group.

    Returns:
        ``PlatformQuote`` with ``AUTH_REQUIRED`` or ``PLATFORM_ERROR`` status.
    """
    leaves = _unwrap_exception_leaves(exc) or [exc]
    for leaf in leaves:
        if isinstance(leaf, AuthRequiredError):
            return PlatformQuote(
                platform=platform,
                status=PlatformQuoteStatus.AUTH_REQUIRED,
                status_reason=f"Run 'bhookh auth login {platform.value}' to reconnect.",
            )
        if isinstance(leaf, httpx.HTTPStatusError) and leaf.response.status_code == 401:
            return PlatformQuote(
                platform=platform,
                status=PlatformQuoteStatus.AUTH_REQUIRED,
                status_reason=f"Session expired (401). Run 'bhookh auth login {platform.value}' to reconnect.",
            )

    for leaf in leaves:
        err_text = str(leaf).lower()
        if "401" in err_text or "unauthorized" in err_text or "token expired" in err_text:
            return PlatformQuote(
                platform=platform,
                status=PlatformQuoteStatus.AUTH_REQUIRED,
                status_reason=f"Session expired. Run 'bhookh auth login {platform.value}' to reconnect.",
            )

    detail = "; ".join(dict.fromkeys(str(leaf) or type(leaf).__name__ for leaf in leaves))
    return PlatformQuote(
        platform=platform,
        status=PlatformQuoteStatus.PLATFORM_ERROR,
        status_reason=f"{platform.value.title()} lookup failed: {detail}",
    )


def _passes_constraints(quote: PlatformQuote, query: FoodQuery) -> bool:
    """Check whether a candidate quote satisfies budget and dietary constraints.

    Args:
        quote: Candidate platform quote.
        query: Parsed user query with constraints.

    Returns:
        ``True`` if the quote satisfies all specified constraints.
    """
    if quote.status is not PlatformQuoteStatus.AVAILABLE or quote.cost is None:
        return False

    budget = query.constraints.max_budget_inr
    if budget is not None and quote.cost.final_payable_inr > budget:
        return False

    dietary = query.constraints.dietary
    if dietary == "veg" and any(item.is_veg is False for item in quote.items):
        return False
    return not (
        dietary == "non_veg" and quote.items and all(item.is_veg is True for item in quote.items)
    )


def _sort_key_for_comparison(comp: RestaurantComparison) -> tuple[int, Decimal]:
    """Produce a ranking sort key favoring cross-platform matches and lowest landed cost.

    Args:
        comp: Paired ``RestaurantComparison``.

    Returns:
        Tuple ``(availability_rank, min_final_payable_inr)``.
    """
    both_avail = (
        comp.swiggy.status is PlatformQuoteStatus.AVAILABLE
        and comp.zomato.status is PlatformQuoteStatus.AVAILABLE
        and comp.swiggy.cost is not None
        and comp.zomato.cost is not None
    )
    prices: list[Decimal] = []
    if comp.swiggy.status is PlatformQuoteStatus.AVAILABLE and comp.swiggy.cost is not None:
        prices.append(comp.swiggy.cost.final_payable_inr)
    if comp.zomato.status is PlatformQuoteStatus.AVAILABLE and comp.zomato.cost is not None:
        prices.append(comp.zomato.cost.final_payable_inr)

    min_price = min(prices) if prices else Decimal("999999.00")
    return (0 if both_avail else 1, min_price)


def build_default_model(
    model_name: str | None = None, settings: BhookhSettings | None = None
) -> BaseChatModel:
    """Instantiate the configured LangChain chat model via ``init_chat_model``.

    Args:
        model_name: Optional explicit model override (e.g. from ``--model``).
        settings: Optional runtime settings.

    Returns:
        Configured ``BaseChatModel`` instance.
    """
    resolved = settings or get_settings()
    chosen = model_name or resolved.model
    api_key = resolved.provider_api_key(chosen)
    if api_key is not None:
        return init_chat_model(chosen, api_key=api_key)
    return init_chat_model(chosen)


def create_parse_query_node(
    *,
    llm: BaseChatModel | None = None,
    query_parser: QueryParserFn | None = None,
    model_name: str | None = None,
    settings: BhookhSettings | None = None,
) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
    """Create the ``parse_query_node`` LangGraph callable.

    Args:
        llm: Optional pre-built LangChain chat model.
        query_parser: Optional custom async parser function (for tests).
        model_name: Optional model identifier string.
        settings: Optional runtime settings.

    Returns:
        Async LangGraph node function returning ``{"parsed_query": FoodQuery}``.
    """

    async def parse_query_node(state: dict[str, Any]) -> dict[str, Any]:
        raw_query = str(state.get("raw_query", "")).strip()
        if is_explicit_order_attempt(raw_query):
            return {
                "parsed_query": FoodQuery(
                    raw_query=raw_query,
                    intent=QueryIntent.ORDER_ATTEMPT,
                )
            }

        if query_parser is not None:
            parsed = await query_parser(raw_query)
            return {"parsed_query": parsed}

        model = llm or build_default_model(model_name=model_name, settings=settings)
        structured = model.with_structured_output(FoodQuery)
        result = await structured.ainvoke(
            [
                SystemMessage(content=_PARSE_SYSTEM_PROMPT),
                HumanMessage(content=raw_query),
            ]
        )
        parsed_query = result if isinstance(result, FoodQuery) else FoodQuery.model_validate(result)
        return {"parsed_query": parsed_query}

    return parse_query_node


def create_platform_node(
    platform: Platform,
    *,
    llm: BaseChatModel | None = None,
    fetcher: PlatformFetcherFn | None = None,
    model_name: str | None = None,
    settings: BhookhSettings | None = None,
) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
    """Create a fault-isolated ``swiggy_node`` or ``zomato_node`` LangGraph worker.

    Args:
        platform: Target platform (``Platform.SWIGGY`` or ``Platform.ZOMATO``).
        llm: Optional pre-built LangChain chat model.
        fetcher: Optional custom async platform fetcher (for deterministic tests).
        model_name: Optional model identifier string.
        settings: Optional runtime settings.

    Returns:
        Async LangGraph node writing only to its platform's state keys.
    """
    quote_key = "swiggy_quote" if platform is Platform.SWIGGY else "zomato_quote"
    candidates_key = "swiggy_candidates" if platform is Platform.SWIGGY else "zomato_candidates"
    resolved_addr_key = (
        "swiggy_resolved_address" if platform is Platform.SWIGGY else "zomato_resolved_address"
    )
    clarification_key = (
        "swiggy_address_clarification"
        if platform is Platform.SWIGGY
        else "zomato_address_clarification"
    )
    platform_name = "Swiggy Food" if platform is Platform.SWIGGY else "Zomato"

    async def platform_node(state: dict[str, Any]) -> dict[str, Any]:
        parsed_query: FoodQuery | None = state.get("parsed_query")
        if parsed_query is None:
            err_quote = PlatformQuote(
                platform=platform,
                status=PlatformQuoteStatus.PLATFORM_ERROR,
                status_reason="Query was not parsed before platform lookup.",
            )
            return {quote_key: err_quote, candidates_key: []}

        address_hint = state.get("address_override") or parsed_query.address_hint

        try:
            if fetcher is not None:
                worker_out = await fetcher(platform, parsed_query, address_hint)
            else:
                worker_out = await _run_live_platform_worker(
                    platform=platform,
                    platform_name=platform_name,
                    parsed_query=parsed_query,
                    address_hint=address_hint,
                    llm=llm or build_default_model(model_name=model_name, settings=settings),
                    settings=settings,
                )

            update: dict[str, Any] = {
                quote_key: worker_out.primary_quote,
                candidates_key: worker_out.candidates,
            }
            if worker_out.resolved_address_label:
                update[resolved_addr_key] = worker_out.resolved_address_label
                update["resolved_address_label"] = worker_out.resolved_address_label
            if worker_out.address_clarification:
                update[clarification_key] = worker_out.address_clarification
            return update
        except Exception as exc:
            classified = _classify_platform_exception(platform, exc)
            return {quote_key: classified, candidates_key: []}

    return platform_node


async def _run_live_platform_worker(
    *,
    platform: Platform,
    platform_name: str,
    parsed_query: FoodQuery,
    address_hint: str | None,
    llm: BaseChatModel,
    settings: BhookhSettings | None,
) -> PlatformWorkerOutput:
    """Connect to the platform's MCP server, load filtered tools, and execute lookup.

    Args:
        platform: Target platform.
        platform_name: Human-readable platform display name.
        parsed_query: Parsed user query.
        address_hint: Optional address label preference.
        llm: LangChain chat model bound to filtered MCP tools.
        settings: Optional runtime settings.

    Returns:
        Structured ``PlatformWorkerOutput`` containing quotes and resolved address label.
    """
    async with open_platform_mcp_session(platform, settings=settings) as session:
        locations = await _fetch_saved_locations(platform, session)
        selection = resolve_delivery_location(locations, address_hint)
        if selection.ambiguous_candidates:
            return PlatformWorkerOutput(
                address_clarification=selection.warning,
                primary_quote=None,
                candidates=[],
            )
        selected_loc = selection.selected
        if selected_loc is None:
            return PlatformWorkerOutput(
                primary_quote=PlatformQuote(
                    platform=platform,
                    status=PlatformQuoteStatus.PLATFORM_ERROR,
                    status_reason=selection.warning or "No saved delivery addresses found.",
                ),
                candidates=[],
            )

        tools = await load_filtered_platform_tools(platform, session)
        system_prompt = _PLATFORM_WORKER_SYSTEM_PROMPT.format(
            platform_name=platform_name,
            address_label=selected_loc.display_name,
        )
        agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=system_prompt,
            response_format=PlatformWorkerOutput,
        )
        user_payload = json.dumps(
            {
                "query": parsed_query.model_dump(mode="json"),
                "selected_address": selected_loc.model_dump(mode="json"),
            },
            indent=2,
        )
        agent_result = await agent.ainvoke({"messages": [HumanMessage(content=user_payload)]})
        structured = agent_result.get("structured_response")
        if isinstance(structured, PlatformWorkerOutput):
            structured.resolved_address_label = selected_loc.display_name
            return structured
        if structured is not None:
            out = PlatformWorkerOutput.model_validate(structured)
            out.resolved_address_label = selected_loc.display_name
            return out

        return PlatformWorkerOutput(
            resolved_address_label=selected_loc.display_name,
            primary_quote=PlatformQuote(
                platform=platform,
                status=PlatformQuoteStatus.PLATFORM_ERROR,
                status_reason=f"{platform_name} worker did not return structured quote data.",
            ),
            candidates=[],
        )


def _needs_clarification(query: FoodQuery, comparisons: list[RestaurantComparison]) -> str | None:
    """Determine if a query is too ambiguous and needs a clarifying question (FR-012).

    Args:
        query: Parsed user query.
        comparisons: Synthesized restaurant comparisons.

    Returns:
        Clarifying question string if needed, otherwise ``None``.
    """
    if (
        query.intent is QueryIntent.CRAVING_DISCOVERY
        and not query.items
        and not query.constraints.cuisine
    ):
        words = query.raw_query.strip().split()
        if len(words) <= 2 and not comparisons:
            return (
                "Could you narrow that down a bit? For example, share a cuisine, dietary "
                "preference (veg/non-veg), or budget in ₹."
            )
    return None


def _build_partial_notices(
    swiggy: PlatformQuote | None,
    zomato: PlatformQuote | None,
) -> list[str]:
    """Collect partial-availability notices when one or both platforms are unavailable.

    Args:
        swiggy: Swiggy Food quote.
        zomato: Zomato quote.

    Returns:
        Deduplicated list of human-readable partial-availability notices.
    """
    notices: list[str] = []
    for quote in (swiggy, zomato):
        if quote is None:
            continue
        if quote.status is not PlatformQuoteStatus.AVAILABLE:
            label = "Swiggy Food" if quote.platform is Platform.SWIGGY else "Zomato"
            reason = quote.status_reason or quote.status.value
            notices.append(f"{label} unavailable ({quote.status.value}): {reason}")
        elif quote.missing_items:
            label = "Swiggy Food" if quote.platform is Platform.SWIGGY else "Zomato"
            missing = ", ".join(quote.missing_items)
            notices.append(f"{label} is missing requested item(s): {missing}.")
    return notices


def _pair_craving_candidates(
    query: FoodQuery,
    swiggy_candidates: list[PlatformQuote],
    zomato_candidates: list[PlatformQuote],
) -> list[RestaurantComparison]:
    """Pair, filter, and rank Swiggy and Zomato candidates for craving discovery.

    Args:
        query: Parsed craving query with constraints.
        swiggy_candidates: Swiggy Food candidate quotes.
        zomato_candidates: Zomato candidate quotes.

    Returns:
        Ranked list of ``RestaurantComparison`` records (cross-platform pairs first,
        followed by clearly labeled single-platform options).
    """
    valid_swiggy = [q for q in swiggy_candidates if _passes_constraints(q, query)]
    valid_zomato = [q for q in zomato_candidates if _passes_constraints(q, query)]

    zomato_by_key: dict[str, PlatformQuote] = {}
    for zq in valid_zomato:
        key = _normalize_restaurant_key(zq.restaurant_name)
        if key and key not in zomato_by_key:
            zomato_by_key[key] = zq

    comparisons: list[RestaurantComparison] = []
    matched_zomato_keys: set[str] = set()

    for sq in valid_swiggy:
        key = _normalize_restaurant_key(sq.restaurant_name)
        zq = zomato_by_key.get(key)
        if zq is not None:
            matched_zomato_keys.add(key)
            warnings = detect_variant_mismatches(sq, zq)
            winner, savings = compute_winner_and_savings(sq, zq)
            comparisons.append(
                RestaurantComparison(
                    canonical_restaurant_name=sq.restaurant_name
                    or zq.restaurant_name
                    or "Matched Restaurant",
                    branch_locality=sq.branch_locality or zq.branch_locality,
                    swiggy=sq,
                    zomato=zq,
                    cheaper_platform=winner,
                    savings_inr=savings,
                    variant_mismatch_warnings=warnings,
                )
            )
        else:
            missing_z = PlatformQuote(
                platform=Platform.ZOMATO,
                status=PlatformQuoteStatus.NOT_LISTED,
                status_reason="Single-platform option: available on Swiggy Food only.",
            )
            comparisons.append(
                RestaurantComparison(
                    canonical_restaurant_name=sq.restaurant_name or "Swiggy Option",
                    branch_locality=sq.branch_locality,
                    swiggy=sq,
                    zomato=missing_z,
                )
            )

    for zq in valid_zomato:
        key = _normalize_restaurant_key(zq.restaurant_name)
        if key in matched_zomato_keys:
            continue
        missing_s = PlatformQuote(
            platform=Platform.SWIGGY,
            status=PlatformQuoteStatus.NOT_LISTED,
            status_reason="Single-platform option: available on Zomato only.",
        )
        comparisons.append(
            RestaurantComparison(
                canonical_restaurant_name=zq.restaurant_name or "Zomato Option",
                branch_locality=zq.branch_locality,
                swiggy=missing_s,
                zomato=zq,
            )
        )

    comparisons.sort(key=_sort_key_for_comparison)
    return comparisons


def synthesize_node(state: dict[str, Any]) -> dict[str, Any]:
    """Synthesize parallel Swiggy and Zomato worker outputs into a ``ComparisonResult``.

    Args:
        state: Current LangGraph ``ComparatorState`` dictionary.

    Returns:
        Dictionary containing ``{"result": ComparisonResult}``.
    """
    parsed_query: FoodQuery = state.get("parsed_query") or FoodQuery(
        raw_query=str(state.get("raw_query", "unknown")),
        intent=QueryIntent.SPECIFIC_DISH,
    )
    resolved_addresses: dict[Platform, str] = {}
    if state.get("swiggy_resolved_address"):
        resolved_addresses[Platform.SWIGGY] = str(state["swiggy_resolved_address"])
    if state.get("zomato_resolved_address"):
        resolved_addresses[Platform.ZOMATO] = str(state["zomato_resolved_address"])

    resolved_address = (
        state.get("resolved_address_label")
        or resolved_addresses.get(Platform.SWIGGY)
        or resolved_addresses.get(Platform.ZOMATO)
        or state.get("address_override")
    )

    if parsed_query.intent is QueryIntent.ORDER_ATTEMPT:
        return {
            "result": ComparisonResult(
                query=parsed_query,
                resolved_address_label=resolved_address,
                resolved_addresses=resolved_addresses,
                comparisons=[],
                read_only_refusal=READ_ONLY_REFUSAL_MESSAGE,
                disclaimer=DEFAULT_DISCLAIMER,
            )
        }

    swiggy_quote: PlatformQuote | None = state.get("swiggy_quote")
    zomato_quote: PlatformQuote | None = state.get("zomato_quote")
    swiggy_candidates: list[PlatformQuote] = list(state.get("swiggy_candidates") or [])
    zomato_candidates: list[PlatformQuote] = list(state.get("zomato_candidates") or [])

    notices = _build_partial_notices(swiggy_quote, zomato_quote)

    address_clarifications: list[str] = []
    if state.get("swiggy_address_clarification"):
        address_clarifications.append(f"Swiggy Food: {state['swiggy_address_clarification']}")
    if state.get("zomato_address_clarification"):
        address_clarifications.append(f"Zomato: {state['zomato_address_clarification']}")

    if address_clarifications:
        return {
            "result": ComparisonResult(
                query=parsed_query,
                resolved_address_label=resolved_address,
                resolved_addresses=resolved_addresses,
                comparisons=[],
                clarification_needed=True,
                clarification_question="\n".join(address_clarifications),
                partial_availability_notices=notices,
                disclaimer=DEFAULT_DISCLAIMER,
            )
        }

    if parsed_query.intent is QueryIntent.CRAVING_DISCOVERY:
        comparisons = _pair_craving_candidates(parsed_query, swiggy_candidates, zomato_candidates)
        clarification_q = _needs_clarification(parsed_query, comparisons)
        return {
            "result": ComparisonResult(
                query=parsed_query,
                resolved_address_label=resolved_address,
                resolved_addresses=resolved_addresses,
                comparisons=comparisons,
                clarification_needed=clarification_q is not None,
                clarification_question=clarification_q,
                partial_availability_notices=notices,
                disclaimer=DEFAULT_DISCLAIMER,
            )
        }

    # SPECIFIC_DISH or MULTI_ITEM_MEAL
    effective_swiggy = swiggy_quote or PlatformQuote(
        platform=Platform.SWIGGY,
        status=PlatformQuoteStatus.PLATFORM_ERROR,
        status_reason="No response received from Swiggy Food worker.",
    )
    effective_zomato = zomato_quote or PlatformQuote(
        platform=Platform.ZOMATO,
        status=PlatformQuoteStatus.PLATFORM_ERROR,
        status_reason="No response received from Zomato worker.",
    )

    canonical_name = (
        effective_swiggy.restaurant_name
        or effective_zomato.restaurant_name
        or parsed_query.restaurant_name
        or (parsed_query.items[0].name if parsed_query.items else parsed_query.raw_query)
    )
    branch = effective_swiggy.branch_locality or effective_zomato.branch_locality
    warnings = detect_variant_mismatches(effective_swiggy, effective_zomato)
    winner, savings = compute_winner_and_savings(effective_swiggy, effective_zomato)

    comparison = RestaurantComparison(
        canonical_restaurant_name=canonical_name,
        branch_locality=branch,
        swiggy=effective_swiggy,
        zomato=effective_zomato,
        cheaper_platform=winner,
        savings_inr=savings,
        variant_mismatch_warnings=warnings,
    )

    return {
        "result": ComparisonResult(
            query=parsed_query,
            resolved_address_label=resolved_address,
            resolved_addresses=resolved_addresses,
            comparisons=[comparison],
            partial_availability_notices=notices,
            disclaimer=DEFAULT_DISCLAIMER,
        )
    }
