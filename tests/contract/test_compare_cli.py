"""CLI contract tests for ``bhookh compare`` (table/JSON output, read-only refusal, partial availability)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bhookh.agent.nodes import READ_ONLY_REFUSAL_MESSAGE
from bhookh.auth.models import Platform
from bhookh.cli.app import app
from bhookh.config import BhookhSettings
from bhookh.models.comparison import (
    ComparisonResult,
    CouponApplied,
    FoodQuery,
    LandedCostBreakdown,
    MatchedItemLine,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryIntent,
    RequestedItem,
    ResolvedAddress,
    RestaurantComparison,
)

runner = CliRunner()


def _sample_result() -> ComparisonResult:
    sw = PlatformQuote(
        platform=Platform.SWIGGY,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Meghana Foods",
        eta_minutes="25-30 mins",
        rating=4.5,
        items=[
            MatchedItemLine(
                requested_name="Chicken Biryani",
                platform_item_name="Meghana Chicken Biryani",
                quantity=1,
                unit_price_inr=Decimal("320.00"),
                variant="Full",
            )
        ],
        cost=LandedCostBreakdown(
            item_subtotal_inr=Decimal("320.00"),
            packaging_fee_inr=Decimal("20.00"),
            delivery_fee_inr=Decimal("30.00"),
            platform_fee_inr=Decimal("10.00"),
            taxes_gst_inr=Decimal("18.00"),
            coupon=CouponApplied(code="SWIGGY50", discount_inr=Decimal("50.00")),
            final_payable_inr=Decimal("348.00"),
        ),
        cart_url="https://www.swiggy.com/checkout",
    )
    zm = PlatformQuote(
        platform=Platform.ZOMATO,
        status=PlatformQuoteStatus.AUTH_REQUIRED,
        status_reason="Run 'bhookh auth login zomato' to reconnect.",
    )
    return ComparisonResult(
        query=FoodQuery(
            raw_query="Chicken Biryani from Meghana Foods",
            intent=QueryIntent.SPECIFIC_DISH,
            restaurant_name="Meghana Foods",
            items=[RequestedItem(name="Chicken Biryani")],
        ),
        resolved_addresses={
            Platform.SWIGGY: ResolvedAddress(
                platform=Platform.SWIGGY,
                address_id="sw-work-1",
                badge="work-4k",
                label="Work",
                display_name="Work",
                formatted_address="WeWork Galaxy, Residency Road",
            ),
        },
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Meghana Foods",
                swiggy=sw,
                zomato=zm,
            )
        ],
        partial_availability_notices=[
            "Zomato unavailable (auth_required): Run 'bhookh auth login zomato' to reconnect."
        ],
    )


def test_compare_cli_json_and_table_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, str | None] = {}

    async def _fake_exec(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del settings
        captured["swiggy_address_id"] = swiggy_address_id
        captured["zomato_address_id"] = zomato_address_id
        captured["address"] = address
        assert entrypoint == "cli"
        assert thread_id is None
        return _sample_result()

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)

    json_res = runner.invoke(
        app,
        [
            "compare",
            "Chicken Biryani from Meghana Foods",
            "--swiggy-address",
            "shantiniketan-4k",
            "--zomato-address",
            "belmondo-7m",
            "--address",
            "Work",
            "--json",
        ],
    )
    assert json_res.exit_code == 0
    assert captured == {
        "swiggy_address_id": "shantiniketan-4k",
        "zomato_address_id": "belmondo-7m",
        "address": "Work",
    }
    payload = json.loads(json_res.stdout)
    assert "resolved_address_label" not in payload
    assert payload["resolved_addresses"]["swiggy"]["badge"] == "work-4k"
    assert payload["ambiguous_addresses"] == {}
    assert payload["comparisons"][0]["swiggy"]["cost"]["final_payable_inr"] == "348.00"
    assert payload["comparisons"][0]["zomato"]["status"] == "auth_required"

    table_res = runner.invoke(app, ["compare", "Chicken Biryani from Meghana Foods"])
    assert table_res.exit_code == 0
    assert "Meghana Foods" in table_res.stdout
    assert "work-4k" in table_res.stdout
    assert "₹348.00" in table_res.stdout
    assert "Partial Availability Notice" in table_res.stdout
    assert "bhookh auth login zomato" in table_res.stdout


def test_compare_cli_read_only_refusal_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_refusal(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del swiggy_address_id, zomato_address_id, address, model, settings, entrypoint, thread_id
        return ComparisonResult(
            query=FoodQuery(raw_query=query, intent=QueryIntent.ORDER_ATTEMPT),
            read_only_refusal=READ_ONLY_REFUSAL_MESSAGE,
        )

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_refusal)

    res = runner.invoke(app, ["compare", "Order Chicken Biryani from Meghana Foods now"])
    assert res.exit_code == 0
    assert "Read-Only Mode" in res.stdout
    assert "cannot place orders" in res.stdout


def test_compare_cli_renders_per_platform_resolved_addresses_with_badges_and_warnings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sample = _sample_result().model_copy(
        update={
            "resolved_addresses": {
                Platform.SWIGGY: ResolvedAddress(
                    platform=Platform.SWIGGY,
                    address_id="987654321",
                    badge="shantiniketan-4k",
                    label="Home",
                    display_name="Home — Prestige Shantiniketan",
                    formatted_address="Flat 402, Prestige Shantiniketan",
                    used_default=False,
                ),
                Platform.ZOMATO: ResolvedAddress(
                    platform=Platform.ZOMATO,
                    address_id="zm-55512",
                    badge="belmondo-7m",
                    label="Other",
                    display_name="Other — Lodha Belmondo",
                    formatted_address="Tower 3, Lodha Belmondo",
                    used_default=True,
                    warning="Address 'Prestige Shantiniketan' not found; fell back to 'Other — Lodha Belmondo' (belmondo-7m).",
                ),
            },
        }
    )

    async def _fake_exec(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del (
            query,
            swiggy_address_id,
            zomato_address_id,
            address,
            model,
            settings,
            entrypoint,
            thread_id,
        )
        return sample

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)

    res = runner.invoke(
        app,
        ["compare", "Chicken Biryani from Meghana Foods", "--address", "Prestige Shantiniketan"],
    )
    assert res.exit_code == 0
    normalized = " ".join(res.stdout.split())
    assert "Home — Prestige Shantiniketan" in normalized
    assert "shantiniketan-4k" in normalized
    assert "Other — Lodha Belmondo" in normalized
    assert "belmondo-7m" in normalized
    assert "(default)" in normalized
    assert "fell back to" in normalized


def test_chat_cli_address_subcommands_and_per_platform_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from unittest.mock import AsyncMock

    from bhookh.auth.models import AuthStatus, DeliveryLocation, PlatformAuthReport

    calls: list[dict[str, str | None]] = []

    seen_thread_ids: list[str | None] = []

    async def _fake_exec(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del model, settings
        assert entrypoint == "chat"
        seen_thread_ids.append(thread_id)
        calls.append(
            {
                "query": query,
                "swiggy_address_id": swiggy_address_id,
                "zomato_address_id": zomato_address_id,
                "address": address,
            }
        )
        return _sample_result()

    sw_loc = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="987654321",
        label="Home",
        formatted_address="Flat 402, Prestige Shantiniketan",
        building_or_society="Prestige Shantiniketan",
        is_default=True,
    )
    fake_auth = AsyncMock()
    fake_auth.status.return_value = [
        PlatformAuthReport(
            platform=Platform.SWIGGY,
            status=AuthStatus.CONNECTED,
            mcp_url="https://mcp.swiggy.com/food",
            saved_addresses_count=1,
            addresses=[sw_loc],
        )
    ]

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)
    monkeypatch.setattr("bhookh.cli.compare_cmd.AuthService", lambda *, settings: fake_auth)

    script = "\n".join(
        [
            "Biryani 1",
            "/address swiggy shantiniketan-4k",
            "/address zomato belmondo-7m",
            "/address",
            "Biryani 2",
            "/address Work",
            "Biryani 3",
            "/address clear",
            "Biryani 4",
            "/exit",
        ]
    )
    res = runner.invoke(
        app,
        ["chat", "--swiggy-address", "initial-sw", "--zomato-address", "initial-zm"],
        input=script + "\n",
    )
    assert res.exit_code == 0
    assert calls == [
        {
            "query": "Biryani 1",
            "swiggy_address_id": "initial-sw",
            "zomato_address_id": "initial-zm",
            "address": None,
        },
        {
            "query": "Biryani 2",
            "swiggy_address_id": "shantiniketan-4k",
            "zomato_address_id": "belmondo-7m",
            "address": None,
        },
        {
            "query": "Biryani 3",
            "swiggy_address_id": None,
            "zomato_address_id": None,
            "address": "Work",
        },
        {
            "query": "Biryani 4",
            "swiggy_address_id": None,
            "zomato_address_id": None,
            "address": None,
        },
    ]
    assert "Badge" in res.stdout
    assert sw_loc.badge in res.stdout
    assert "bhookh[sw:shantiniketan-4k,zm:belmondo-7m]>" in res.stdout
    assert "bhookh[hint:Work]>" in res.stdout
    assert len(seen_thread_ids) == 4
    assert len(set(seen_thread_ids)) == 1
    assert seen_thread_ids[0] is not None


def test_chat_cli_address_change_clears_pending_clarification_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queries: list[str] = []

    async def _fake_exec(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del swiggy_address_id, zomato_address_id, address, model, settings, entrypoint, thread_id
        queries.append(query)
        if len(queries) == 1:
            return ComparisonResult(
                query=FoodQuery(raw_query=query, intent=QueryIntent.SPECIFIC_DISH),
                clarification_needed=True,
                clarification_question="Saved Swiggy Food address 'stale-1' no longer exists.",
            )
        return _sample_result()

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)

    script = "\n".join(
        [
            "Biryani from Meghana Foods",
            "/address swiggy shantiniketan-4k",
            "Biryani from Meghana Foods",
            "/exit",
        ]
    )
    res = runner.invoke(app, ["chat", "--swiggy-address", "stale-1"], input=script + "\n")
    assert res.exit_code == 0
    assert queries == [
        "Biryani from Meghana Foods",
        "Biryani from Meghana Foods",
    ]


@pytest.mark.use_real_dotenv
def test_compare_cli_flag_overrides_shell_and_dotenv_model(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("MODEL", raising=False)
    (tmp_path / ".env").write_text("MODEL=dotenv:model\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    captured: dict[str, str | None] = {}

    async def _fake_exec(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del query, swiggy_address_id, zomato_address_id, address, entrypoint, thread_id
        captured["cli_model"] = model
        captured["env_model"] = settings.model
        return _sample_result()

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)

    # 1) .env supplies MODEL when shell env and --model are unset
    res_dotenv = runner.invoke(app, ["compare", "Chicken Biryani from Meghana Foods", "--json"])
    assert res_dotenv.exit_code == 0
    assert captured["cli_model"] is None
    assert captured["env_model"] == "dotenv:model"

    # 2) Shell env overrides .env, and --model CLI flag overrides both
    monkeypatch.setenv("MODEL", "shell:model")
    res_cli = runner.invoke(
        app,
        ["compare", "Chicken Biryani from Meghana Foods", "--model", "cli:model", "--json"],
    )
    assert res_cli.exit_code == 0
    assert captured["cli_model"] == "cli:model"
    assert captured["env_model"] == "shell:model"


def test_compare_cli_renders_cart_links_for_both_apps_with_osc8_and_raw_urls() -> None:
    from io import StringIO

    from rich.console import Console

    from bhookh.cli.render import render_comparison_result

    sw = _sample_result().comparisons[0].swiggy
    zm = PlatformQuote(
        platform=Platform.ZOMATO,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Meghana Foods",
        eta_minutes="30 mins",
        rating=4.3,
        items=sw.items,
        cost=LandedCostBreakdown(
            item_subtotal_inr=Decimal("320.00"),
            delivery_fee_inr=Decimal("35.00"),
            taxes_gst_inr=Decimal("17.00"),
            final_payable_inr=Decimal("372.00"),
        ),
        cart_url="https://www.zomato.com/cart",
    )
    result = ComparisonResult(
        query=_sample_result().query,
        resolved_addresses=_sample_result().resolved_addresses,
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Meghana Foods",
                swiggy=sw,
                zomato=zm,
                cheaper_platform=Platform.SWIGGY,
                savings_inr=Decimal("24.00"),
            )
        ],
    )

    buf = StringIO()
    console = Console(file=buf, force_terminal=True, color_system="truecolor", width=160)
    render_comparison_result(result, console=console)
    rendered = buf.getvalue()

    assert "Cart Links" in rendered
    assert "Open Swiggy Food Cart" in rendered
    assert "https://www.swiggy.com/checkout" in rendered
    assert "\x1b]8;id=" in rendered
    assert "Open Zomato Cart" in rendered
    assert "https://www.zomato.com/cart" in rendered


def test_compare_cli_renders_unavailable_missing_link_and_partial_cart_states() -> None:
    from io import StringIO

    from rich.console import Console

    from bhookh.cli.render import render_comparison_result

    sw_no_link = PlatformQuote(
        platform=Platform.SWIGGY,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Punjab Grill",
        items=_sample_result().comparisons[0].swiggy.items,
        cost=_sample_result().comparisons[0].swiggy.cost,
        cart_url=None,
    )
    zm_partial = PlatformQuote(
        platform=Platform.ZOMATO,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Punjab Grill",
        items=_sample_result().comparisons[0].swiggy.items,
        missing_items=["Gulab Jamun"],
        cost=_sample_result().comparisons[0].swiggy.cost,
        cart_url="https://www.zomato.com/cart",
    )
    sw_avail_link = _sample_result().comparisons[0].swiggy
    zm_unavail = _sample_result().comparisons[0].zomato

    result = ComparisonResult(
        query=_sample_result().query,
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Punjab Grill",
                swiggy=sw_no_link,
                zomato=zm_partial,
            ),
            RestaurantComparison(
                canonical_restaurant_name="Meghana Foods",
                swiggy=sw_avail_link,
                zomato=zm_unavail,
            ),
        ],
    )

    buf = StringIO()
    console = Console(file=buf, force_terminal=False, width=160)
    render_comparison_result(result, console=console)
    rendered = buf.getvalue()

    assert "No direct link returned" in rendered
    assert "partial cart" in rendered.lower()
    assert "https://www.zomato.com/cart" in rendered
    assert "https://www.swiggy.com/checkout" in rendered
    assert "Unavailable" in rendered


def test_compare_cli_json_exposes_cart_url_or_null(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_exec(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del (
            query,
            swiggy_address_id,
            zomato_address_id,
            address,
            model,
            settings,
            entrypoint,
            thread_id,
        )
        return _sample_result()

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)

    res = runner.invoke(
        app,
        ["compare", "Chicken Biryani from Meghana Foods", "--json"],
    )
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    comp = payload["comparisons"][0]
    assert comp["swiggy"]["cart_url"] == "https://www.swiggy.com/checkout"
    assert "cart_url" in comp["zomato"]
    assert comp["zomato"]["cart_url"] is None


def test_compare_cli_renders_reconciliation_rows_and_json_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from io import StringIO

    from rich.console import Console

    from bhookh.cli.render import render_comparison_result

    sw = PlatformQuote(
        platform=Platform.SWIGGY,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Burger King",
        branch_locality="Primrose Apartment",
        items=[
            MatchedItemLine(
                requested_name="Crispy Veg Burger",
                platform_item_name="Crispy Veg Burger!",
                quantity=1,
                unit_price_inr=Decimal("75.00"),
            )
        ],
        cost=LandedCostBreakdown(
            item_subtotal_inr=Decimal("75.00"),
            other_charges_inr=Decimal("26.98"),
            rounding_adjustment_inr=Decimal("0.02"),
            final_payable_inr=Decimal("102.00"),
        ),
    )
    zm = PlatformQuote(
        platform=Platform.ZOMATO,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name="Burger King",
        branch_locality="Primrose Apartment",
        items=[
            MatchedItemLine(
                requested_name="Crispy Veg Burger",
                platform_item_name="Crispy Veg Burger.",
                quantity=1,
                unit_price_inr=Decimal("75.00"),
            )
        ],
        cost=LandedCostBreakdown(
            item_subtotal_inr=Decimal("75.00"),
            delivery_fee_inr=Decimal("66.00"),
            platform_fee_inr=Decimal("14.99"),
            taxes_gst_inr=Decimal("5.26"),
            other_discount_inr=Decimal("63.74"),
            other_discount_label="Free delivery waiver",
            final_payable_inr=Decimal("97.51"),
        ),
    )
    result = ComparisonResult(
        query=FoodQuery(
            raw_query="burger from burger king",
            intent=QueryIntent.SPECIFIC_DISH,
            restaurant_name="Burger King",
        ),
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Burger King",
                branch_locality="Primrose Apartment",
                swiggy=sw,
                zomato=zm,
                cheaper_platform=Platform.ZOMATO,
                savings_inr=Decimal("4.49"),
            )
        ],
    )

    buf = StringIO()
    console = Console(file=buf, force_terminal=False, width=160)
    render_comparison_result(result, console=console)
    rendered = buf.getvalue()

    assert "Other Charges" in rendered
    assert "₹26.98" in rendered
    assert "Discount / Waiver" in rendered
    assert "-₹63.74" in rendered
    assert "Free delivery waiver" in rendered
    assert "Rounding" in rendered
    assert "+₹0.02" in rendered
    assert "Unexplained Adj." not in rendered

    # When an unexplained discrepancy exists, surface both the row and notice
    zm_gap = zm.model_copy(
        update={
            "cost": LandedCostBreakdown(
                item_subtotal_inr=Decimal("75.00"),
                delivery_fee_inr=Decimal("66.00"),
                platform_fee_inr=Decimal("14.99"),
                taxes_gst_inr=Decimal("5.26"),
                final_payable_inr=Decimal("97.51"),
            )
        }
    )
    gap_result = ComparisonResult(
        query=result.query,
        comparisons=[
            RestaurantComparison(
                canonical_restaurant_name="Burger King",
                swiggy=sw,
                zomato=zm_gap,
                cheaper_platform=Platform.ZOMATO,
                savings_inr=Decimal("4.49"),
            )
        ],
    )
    gap_buf = StringIO()
    render_comparison_result(
        gap_result, console=Console(file=gap_buf, force_terminal=False, width=160)
    )
    gap_rendered = gap_buf.getvalue()
    assert "Unexplained Adj." in gap_rendered
    assert "-₹63.74" in gap_rendered
    assert "authoritative" in gap_rendered.lower()

    # JSON output exposes reconciliation fields
    async def _fake_exec(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del (
            query,
            swiggy_address_id,
            zomato_address_id,
            address,
            model,
            settings,
            entrypoint,
            thread_id,
        )
        return result

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)
    json_res = runner.invoke(app, ["compare", "burger from burger king", "--json"])
    assert json_res.exit_code == 0
    payload = json.loads(json_res.stdout)
    zm_cost = payload["comparisons"][0]["zomato"]["cost"]
    assert zm_cost["other_discount_inr"] == "63.74"
    assert zm_cost["other_discount_label"] == "Free delivery waiver"
    assert zm_cost["reconciliation_diff_inr"] == "0.00"
    assert zm_cost["is_reconciled"] is True
    sw_cost = payload["comparisons"][0]["swiggy"]["cost"]
    assert sw_cost["other_charges_inr"] == "26.98"
    assert sw_cost["rounding_adjustment_inr"] == "0.02"


def test_compare_cli_omits_zero_adjustment_rows_for_clean_bill() -> None:
    from io import StringIO

    from rich.console import Console

    from bhookh.cli.render import render_comparison_result

    result = _sample_result()
    buf = StringIO()
    render_comparison_result(result, console=Console(file=buf, force_terminal=False, width=160))
    rendered = buf.getvalue()
    assert "Other Charges" not in rendered
    assert "Discount / Waiver" not in rendered
    assert "Rounding" not in rendered
    assert "Unexplained Adj." not in rendered


def test_render_comparison_result_requires_console() -> None:
    import inspect

    from bhookh.cli.render import render_comparison_result

    with pytest.raises(TypeError):
        inspect.signature(render_comparison_result).bind(_sample_result())


def test_compare_and_chat_fail_fast_on_invalid_tracing_and_flush_on_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flush_calls: list[float] = []
    monkeypatch.setattr(
        "bhookh.cli.compare_cmd.flush_tracing",
        lambda timeout=5.0: flush_calls.append(timeout),
    )

    async def _fake_exec(
        query: str,
        *,
        swiggy_address_id: str | None = None,
        zomato_address_id: str | None = None,
        address: str | None = None,
        model: str | None = None,
        settings: BhookhSettings,
        entrypoint: str,
        thread_id: str | None,
    ) -> ComparisonResult:
        del (
            query,
            swiggy_address_id,
            zomato_address_id,
            address,
            model,
            settings,
            entrypoint,
            thread_id,
        )
        return _sample_result()

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)

    ok_res = runner.invoke(app, ["compare", "Chicken Biryani", "--json"])
    assert ok_res.exit_code == 0
    assert flush_calls == [5.0]

    # Fail-fast on missing LANGSMITH_API_KEY when LANGSMITH_TRACING=true
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    bad_compare = runner.invoke(app, ["compare", "Chicken Biryani", "--json"])
    assert bad_compare.exit_code == 1
    assert "LANGSMITH_API_KEY" in bad_compare.stderr
    assert bad_compare.stdout == ""

    bad_chat = runner.invoke(app, ["chat"], input="/exit\n")
    assert bad_chat.exit_code == 1
    assert "LANGSMITH_API_KEY" in bad_chat.stderr
    assert bad_chat.stdout == ""
