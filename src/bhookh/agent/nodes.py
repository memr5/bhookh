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

from bhookh.agent.middleware import TokenReductionMiddleware
from bhookh.auth.models import Platform
from bhookh.auth.provider import AuthRequiredError
from bhookh.config import BhookhSettings, get_settings
from bhookh.mcp.addresses import fetch_saved_addresses, resolve_delivery_location
from bhookh.mcp.client import (
    CartSnapshot,
    load_filtered_platform_tools,
    open_platform_mcp_session,
)
from bhookh.mcp.errors import (
    format_leaf_errors,
    format_rate_limit_message,
    is_rate_limit_error,
    is_unauthorized_error,
    unwrap_exception_leaves,
)
from bhookh.models.comparison import (
    DEFAULT_DISCLAIMER,
    ComparisonResult,
    DeliveryLocation,
    FoodQuery,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryIntent,
    ResolvedAddress,
    RestaurantComparison,
    compute_winner_and_savings,
    detect_variant_mismatches,
)

READ_ONLY_REFUSAL_MESSAGE = (
    "bhookh Phase 1 is strictly read-only and cannot place orders, initiate payments, or "
    "submit checkouts on Swiggy or Zomato. You can compare landed prices here, and any "
    "compared items are left in your app cart so you can complete checkout manually."
)

SWIGGY_CHECKOUT_URL = "https://www.swiggy.com/checkout"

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

_SWIGGY_SYSTEM_PROMPT = """\
You are a read-only food delivery price-lookup worker for Swiggy Food.
Find the exact live landed cost using the provided MCP tools.

Rules:
1. Never place an order, check out, or initiate payment.
2. Pass `selected_address.address_id` directly as `addressId` on search, menu, and cart calls.
3. For specific dishes or multi-item meals:
   - Always call `search_restaurants` first before reporting `not_listed`; never return a final
     quote before running a search tool. Then search the menu and update the cart with the exact
     requested items and quantities.
   - For customizable items with mandatory addon groups (`[REQUIRED]`, `min >= 1`), include valid
     `{group_id, choice_id}` selections matching the chosen variant (user preferences first;
     otherwise minimum required ₹0 options, or lowest-priced valid options).
   - Fetch coupons and apply the single best eligible alphanumeric promo code (never a UUID;
     exclude bank/card/UPI-only offers).
   - Skip `get_food_cart` when cart and coupon responses already supply item subtotal,
     charges/taxes, discount, and final payable total in INR.
   - Reconcile cost lines honestly: put pure GST/tax in `taxes_gst_inr`, bundled/combined charges
     (e.g. "Taxes & Charges" without GST split, small-order fee) in `other_charges_inr`,
     non-coupon waivers/discounts in `other_discount_inr` (with `other_discount_label`; never
     double-count with `coupon`), and minor rounding in `rounding_adjustment_inr`. Record the
     live payable total verbatim in `final_payable_inr`.
   - Record any returned cart/checkout URL verbatim in `cart_url`; never fabricate one (else `null`).
   - Leave compared items in the cart.
   - If an item is out of stock (`inStock: 0`) or missing, record its name in `missing_items`.
   - If an item is `inStock: 1` but cart update fails (e.g. `INVALID_ADDON`, non-zero `statusCode`,
     or `successful: false`), retry with the missing required addons; if it still fails, report
     `status: "platform_error"` with the rejection reason rather than `"out_of_stock"`.
4. For craving discovery, return up to 3 top matching options respecting query constraints.
5. Report rating, distance, ETA, portion/variant labels, and any unavailable status
   (`not_listed`, `closed`, `out_of_stock`, `platform_error`) with a clear `status_reason`.
"""

_ZOMATO_SYSTEM_PROMPT = """\
You are a read-only food delivery price-lookup worker for Zomato.
Find the exact live landed cost using the provided MCP tools.

Rules:
1. Never place an order, check out, or initiate payment.
2. Pass `selected_address.address_id` directly as `address_id` on search, menu, and cart calls.
3. For specific dishes or multi-item meals:
   - Always call `get_restaurants_for_keyword` first before reporting `not_listed`; never return a
     final quote before running a search tool. Then fetch menu details and create the cart with the
     exact requested items and quantities.
   - For customizable items with mandatory addon groups (`[REQUIRED]`, `min >= 1`), include valid
     `{group_id, choice_id}` selections matching the chosen variant (user preferences first;
     otherwise minimum required ₹0 options, or lowest-priced valid options).
   - Trust `total_amount` from `create_cart` as the final payable total in INR alongside any
     returned item subtotal, charges/taxes, and applied coupon discount.
   - Reconcile cost lines honestly: if a delivery/platform fee is waived or discounted (e.g. Gold
     free delivery), record the net fee paid or record both the gross fee and matching waiver in
     `other_discount_inr` (with `other_discount_label`; never double-count with `coupon`). Put
     pure GST in `taxes_gst_inr`, combined/non-tax charges in `other_charges_inr`, and minor
     bill rounding in `rounding_adjustment_inr`.
   - Copy `cart_url` verbatim when returned by the tools; never fabricate one (else `null`).
   - Leave compared items in the cart.
   - If an item is out of stock (`inStock: 0`) or missing, record its name in `missing_items`.
   - If an item is `inStock: 1` but cart creation fails (e.g. `INVALID_ADDON`, non-zero `statusCode`,
     or `successful: false`), retry with the missing required addons; if it still fails, report
     `status: "platform_error"` with the rejection reason rather than `"out_of_stock"`.
4. For craving discovery, return up to 3 top matching options respecting query constraints.
5. Report rating, distance, ETA, portion/variant labels, and any unavailable status
   (`not_listed`, `closed`, `out_of_stock`, `platform_error`) with a clear `status_reason`.
"""


class SinglePlatformQuoteOutput(BaseModel):
    """Slim structured output schema for single-dish and multi-item live workers.

    Attributes:
        quote: Single restaurant quote, or ``None`` if no quote could be assembled.
    """

    quote: PlatformQuote | None = None


class CravingCandidatesOutput(BaseModel):
    """Slim structured output schema for craving-discovery live workers.

    Attributes:
        candidates: Candidate restaurant quotes matching the user's craving.
    """

    candidates: list[PlatformQuote] = Field(default_factory=list)


class PlatformWorkerOutput(BaseModel):
    """Structured response produced by a platform tool-calling worker.

    Attributes:
        resolved_address: Structured resolved delivery address used during lookup.
        ambiguous_addresses: Matching candidate addresses when ``address_hint`` matched 2+ entries.
        address_clarification: Optional disambiguation or stale-ID reselection prompt.
        primary_quote: Primary platform quote for specific-dish or multi-item queries.
        candidates: Candidate quotes for craving-discovery queries.
    """

    resolved_address: ResolvedAddress | None = None
    ambiguous_addresses: list[DeliveryLocation] = Field(default_factory=list)
    address_clarification: str | None = None
    primary_quote: PlatformQuote | None = None
    candidates: list[PlatformQuote] = Field(default_factory=list)


def build_compact_user_payload(
    parsed_query: FoodQuery,
    selected_loc: DeliveryLocation,
) -> str:
    """Serialize a parsed query and selected delivery address as compact JSON.

    Args:
        parsed_query: Parsed user food query.
        selected_loc: Disambiguated saved delivery address for the platform.

    Returns:
        Compact UTF-8 JSON string omitting ``None`` and default query fields while
        retaining ``raw_query`` and minimal address identifiers.
    """
    query_data = parsed_query.model_dump(mode="json", exclude_none=True, exclude_defaults=True)
    query_data.setdefault("raw_query", parsed_query.raw_query)
    payload = {
        "query": query_data,
        "selected_address": {
            "address_id": selected_loc.address_id,
            "label": selected_loc.display_name,
        },
    }
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def _convert_worker_output(
    structured: Any,
    resolved_address: ResolvedAddress,
) -> PlatformWorkerOutput:
    """Convert a slim or full worker structured response into ``PlatformWorkerOutput``.

    Args:
        structured: ``SinglePlatformQuoteOutput``, ``CravingCandidatesOutput``, or
            ``PlatformWorkerOutput`` returned by ``create_agent``.
        resolved_address: Structured resolved delivery address used for the lookup.

    Returns:
        Normalized ``PlatformWorkerOutput`` with ``resolved_address`` populated.
    """
    if isinstance(structured, SinglePlatformQuoteOutput):
        return PlatformWorkerOutput(
            resolved_address=resolved_address,
            primary_quote=structured.quote,
            candidates=[],
        )
    if isinstance(structured, CravingCandidatesOutput):
        return PlatformWorkerOutput(
            resolved_address=resolved_address,
            primary_quote=None,
            candidates=list(structured.candidates),
        )
    if isinstance(structured, PlatformWorkerOutput):
        structured.resolved_address = resolved_address
        return structured
    out = PlatformWorkerOutput.model_validate(structured)
    out.resolved_address = resolved_address
    return out


QueryParserFn = Callable[[str], Awaitable[FoodQuery]]
PlatformFetcherFn = Callable[
    [Platform, FoodQuery, str | None, str | None],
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


def _classify_platform_exception(platform: Platform, exc: BaseException) -> PlatformQuote:
    """Classify a platform worker exception into a safe ``PlatformQuote``.

    Args:
        platform: Platform where the error occurred.
        exc: Raised exception or exception group.

    Returns:
        ``PlatformQuote`` with ``AUTH_REQUIRED`` or ``PLATFORM_ERROR`` status.
    """
    leaves = unwrap_exception_leaves(exc) or [exc]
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

    if is_rate_limit_error(leaves):
        return PlatformQuote(
            platform=platform,
            status=PlatformQuoteStatus.PLATFORM_ERROR,
            status_reason=format_rate_limit_message(platform),
        )

    if is_unauthorized_error(leaves):
        return PlatformQuote(
            platform=platform,
            status=PlatformQuoteStatus.AUTH_REQUIRED,
            status_reason=f"Session expired. Run 'bhookh auth login {platform.value}' to reconnect.",
        )

    return PlatformQuote(
        platform=platform,
        status=PlatformQuoteStatus.PLATFORM_ERROR,
        status_reason=f"{platform.value.title()} lookup failed: {format_leaf_errors(leaves)}",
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
        return init_chat_model(chosen, api_key=api_key, temperature=0)
    return init_chat_model(chosen, temperature=0)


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
    explicit_id_key = "swiggy_address_id" if platform is Platform.SWIGGY else "zomato_address_id"
    resolved_addr_key = (
        "swiggy_resolved_address" if platform is Platform.SWIGGY else "zomato_resolved_address"
    )
    ambiguous_key = (
        "swiggy_ambiguous_addresses"
        if platform is Platform.SWIGGY
        else "zomato_ambiguous_addresses"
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

        explicit_address_id = (str(state.get(explicit_id_key) or "")).strip() or None
        hint_override = (str(state.get("address_hint_override") or "")).strip() or None
        in_query_hint = (parsed_query.address_hint or "").strip() or None
        address_hint = hint_override or in_query_hint

        try:
            if fetcher is not None:
                worker_out = await fetcher(
                    platform,
                    parsed_query,
                    explicit_address_id,
                    address_hint,
                )
            else:
                worker_out = await _run_live_platform_worker(
                    platform=platform,
                    platform_name=platform_name,
                    parsed_query=parsed_query,
                    explicit_address_id=explicit_address_id,
                    address_hint=address_hint,
                    llm=llm or build_default_model(model_name=model_name, settings=settings),
                    settings=settings,
                )

            update: dict[str, Any] = {
                quote_key: worker_out.primary_quote,
                candidates_key: worker_out.candidates,
            }
            if worker_out.resolved_address is not None:
                update[resolved_addr_key] = worker_out.resolved_address
            if worker_out.ambiguous_addresses:
                update[ambiguous_key] = list(worker_out.ambiguous_addresses)
            if worker_out.address_clarification:
                update[clarification_key] = worker_out.address_clarification
            return update
        # Single-platform fault-isolation boundary: catch heterogeneous MCP/LLM/TaskGroup
        # failures so the sibling platform's quote still renders cleanly.
        except Exception as exc:
            classified = _classify_platform_exception(platform, exc)
            return {quote_key: classified, candidates_key: []}

    return platform_node


async def _run_live_platform_worker(
    *,
    platform: Platform,
    platform_name: str,
    parsed_query: FoodQuery,
    explicit_address_id: str | None = None,
    address_hint: str | None = None,
    llm: BaseChatModel,
    settings: BhookhSettings | None,
) -> PlatformWorkerOutput:
    """Connect to the platform's MCP server, load filtered tools, and execute lookup.

    Args:
        platform: Target platform.
        platform_name: Human-readable platform display name.
        parsed_query: Parsed user query.
        explicit_address_id: Optional explicit native platform address ID or badge.
        address_hint: Optional free-text address preference.
        llm: LangChain chat model bound to filtered MCP tools.
        settings: Optional runtime settings.

    Returns:
        Structured ``PlatformWorkerOutput`` containing quotes and resolved address metadata.
    """
    async with open_platform_mcp_session(platform, settings=settings) as session:
        locations = await _fetch_saved_locations(platform, session)
        selection = resolve_delivery_location(
            locations,
            address_id=explicit_address_id,
            address_hint=address_hint,
        )
        if selection.stale_address_id:
            return PlatformWorkerOutput(
                address_clarification=selection.warning,
                primary_quote=None,
                candidates=[],
            )
        if selection.ambiguous_candidates:
            return PlatformWorkerOutput(
                ambiguous_addresses=list(selection.ambiguous_candidates),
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

        resolved_addr = ResolvedAddress(
            platform=platform,
            address_id=selected_loc.address_id,
            badge=selected_loc.badge,
            label=selected_loc.label,
            display_name=selected_loc.display_name,
            formatted_address=selected_loc.formatted_address,
            used_default=selection.used_default,
            warning=selection.warning,
        )

        cart_snapshot = CartSnapshot()
        tools = await load_filtered_platform_tools(
            platform,
            session,
            apply_worker_overrides=True,
            cart_snapshot=cart_snapshot,
        )
        system_prompt = (
            _SWIGGY_SYSTEM_PROMPT if platform is Platform.SWIGGY else _ZOMATO_SYSTEM_PROMPT
        )
        response_schema: type[BaseModel] = (
            CravingCandidatesOutput
            if parsed_query.intent is QueryIntent.CRAVING_DISCOVERY
            else SinglePlatformQuoteOutput
        )
        middleware = TokenReductionMiddleware(
            platform=platform,
            intent=parsed_query.intent,
            cart_snapshot=cart_snapshot,
        )
        agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=system_prompt,
            middleware=[middleware],
            response_format=response_schema,
        )
        user_payload = build_compact_user_payload(parsed_query, selected_loc)
        agent_result = await agent.ainvoke({"messages": [HumanMessage(content=user_payload)]})
        structured = agent_result.get("structured_response")
        if structured is not None:
            worker_out = _convert_worker_output(structured, resolved_addr)
            if (
                platform is Platform.SWIGGY
                and worker_out.primary_quote is not None
                and worker_out.primary_quote.status is PlatformQuoteStatus.AVAILABLE
                and worker_out.primary_quote.cart_url is None
                and cart_snapshot.cart_id is not None
                and cart_snapshot.cart_id.strip()
            ):
                worker_out.primary_quote.cart_url = SWIGGY_CHECKOUT_URL
            return worker_out

        return PlatformWorkerOutput(
            resolved_address=resolved_addr,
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
    resolved_addresses: dict[Platform, ResolvedAddress] = {}
    if isinstance(state.get("swiggy_resolved_address"), ResolvedAddress):
        resolved_addresses[Platform.SWIGGY] = state["swiggy_resolved_address"]
    if isinstance(state.get("zomato_resolved_address"), ResolvedAddress):
        resolved_addresses[Platform.ZOMATO] = state["zomato_resolved_address"]

    ambiguous_addresses: dict[Platform, list[DeliveryLocation]] = {}
    if state.get("swiggy_ambiguous_addresses"):
        ambiguous_addresses[Platform.SWIGGY] = list(state["swiggy_ambiguous_addresses"])
    if state.get("zomato_ambiguous_addresses"):
        ambiguous_addresses[Platform.ZOMATO] = list(state["zomato_ambiguous_addresses"])

    if parsed_query.intent is QueryIntent.ORDER_ATTEMPT:
        return {
            "result": ComparisonResult(
                query=parsed_query,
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

    has_any_quote_or_candidates = bool(
        swiggy_quote is not None
        or zomato_quote is not None
        or swiggy_candidates
        or zomato_candidates
    )
    address_clarification_question = (
        "\n".join(address_clarifications) if address_clarifications else None
    )

    if address_clarifications and (ambiguous_addresses or not has_any_quote_or_candidates):
        return {
            "result": ComparisonResult(
                query=parsed_query,
                resolved_addresses=resolved_addresses,
                ambiguous_addresses=ambiguous_addresses,
                comparisons=[],
                clarification_needed=True,
                clarification_question=address_clarification_question,
                partial_availability_notices=notices,
                disclaimer=DEFAULT_DISCLAIMER,
            )
        }

    if parsed_query.intent is QueryIntent.CRAVING_DISCOVERY:
        comparisons = _pair_craving_candidates(parsed_query, swiggy_candidates, zomato_candidates)
        clarification_q = address_clarification_question or _needs_clarification(
            parsed_query, comparisons
        )
        return {
            "result": ComparisonResult(
                query=parsed_query,
                resolved_addresses=resolved_addresses,
                ambiguous_addresses=ambiguous_addresses,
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
        status_reason=(
            str(state["swiggy_address_clarification"])
            if state.get("swiggy_address_clarification")
            else "No response received from Swiggy Food worker."
        ),
    )
    effective_zomato = zomato_quote or PlatformQuote(
        platform=Platform.ZOMATO,
        status=PlatformQuoteStatus.PLATFORM_ERROR,
        status_reason=(
            str(state["zomato_address_clarification"])
            if state.get("zomato_address_clarification")
            else "No response received from Zomato worker."
        ),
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
            resolved_addresses=resolved_addresses,
            ambiguous_addresses=ambiguous_addresses,
            comparisons=[comparison],
            clarification_needed=address_clarification_question is not None,
            clarification_question=address_clarification_question,
            partial_availability_notices=notices,
            disclaimer=DEFAULT_DISCLAIMER,
        )
    }
