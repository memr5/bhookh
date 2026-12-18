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
