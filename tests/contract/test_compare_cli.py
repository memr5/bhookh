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
        resolved_address_label="Work",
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
    async def _fake_exec(
        query: str, *, address: str | None = None, model: str | None = None
    ) -> ComparisonResult:
        return _sample_result()

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)

    json_res = runner.invoke(
        app,
        ["compare", "Chicken Biryani from Meghana Foods", "--address", "Work", "--json"],
    )
    assert json_res.exit_code == 0
    payload = json.loads(json_res.stdout)
    assert payload["resolved_address_label"] == "Work"
    assert payload["comparisons"][0]["swiggy"]["cost"]["final_payable_inr"] == "348.00"
    assert payload["comparisons"][0]["zomato"]["status"] == "auth_required"

    table_res = runner.invoke(app, ["compare", "Chicken Biryani from Meghana Foods"])
    assert table_res.exit_code == 0
    assert "Meghana Foods" in table_res.stdout
    assert "₹348.00" in table_res.stdout
    assert "Partial Availability Notice" in table_res.stdout
    assert "bhookh auth login zomato" in table_res.stdout


def test_compare_cli_read_only_refusal_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_refusal(
        query: str, *, address: str | None = None, model: str | None = None
    ) -> ComparisonResult:
        return ComparisonResult(
            query=FoodQuery(raw_query=query, intent=QueryIntent.ORDER_ATTEMPT),
            read_only_refusal=READ_ONLY_REFUSAL_MESSAGE,
        )

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_refusal)

    res = runner.invoke(app, ["compare", "Order Chicken Biryani from Meghana Foods now"])
    assert res.exit_code == 0
    assert "Read-Only Mode" in res.stdout
    assert "cannot place orders" in res.stdout


def test_compare_cli_renders_per_platform_resolved_addresses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sample = _sample_result().model_copy(
        update={
            "resolved_address_label": "Home — Lodha Belmondo",
            "resolved_addresses": {
                Platform.SWIGGY: "Home — Lodha Belmondo",
                Platform.ZOMATO: "Other — Lodha Belmondo",
            },
        }
    )

    async def _fake_exec(
        query: str, *, address: str | None = None, model: str | None = None
    ) -> ComparisonResult:
        return sample

    monkeypatch.setattr("bhookh.cli.compare_cmd._execute_comparison", _fake_exec)

    res = runner.invoke(
        app,
        ["compare", "Chicken Biryani from Meghana Foods", "--address", "Lodha Belmondo"],
    )
    assert res.exit_code == 0
    normalized = " ".join(res.stdout.split())
    assert "Home — Lodha Belmondo" in normalized
    assert "Other — Lodha Belmondo" in normalized


@pytest.mark.use_real_dotenv
def test_compare_cli_flag_overrides_shell_and_dotenv_model(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from bhookh.config import get_settings

    monkeypatch.delenv("MODEL", raising=False)
    (tmp_path / ".env").write_text("MODEL=dotenv:model\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    captured: dict[str, str | None] = {}

    async def _fake_exec(
        query: str, *, address: str | None = None, model: str | None = None
    ) -> ComparisonResult:
        captured["cli_model"] = model
        captured["env_model"] = get_settings().model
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
        resolved_address_label="Work",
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
        query: str, *, address: str | None = None, model: str | None = None
    ) -> ComparisonResult:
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
        query: str, *, address: str | None = None, model: str | None = None
    ) -> ComparisonResult:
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
