"""CLI contract tests for ``bhookh auth login|status|refresh|logout``."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from rich.console import Console
from typer.testing import CliRunner

from bhookh.auth.models import AuthStatus, DeliveryLocation, Platform, PlatformAuthReport
from bhookh.cli.app import app
from bhookh.cli.render import render_oauth_link

runner = CliRunner()


def test_render_oauth_link_prints_clickable_and_raw_url() -> None:
    buf = StringIO()
    console = Console(file=buf, force_terminal=True, width=120)
    url = "https://mcp.swiggy.com/auth/authorize?client_id=abc&code_challenge=xyz"
    render_oauth_link(Platform.SWIGGY, url, console=console)
    output = buf.getvalue()
    assert "Swiggy Food" in output
    assert "Open Authorization Page" in output
    assert url in output


def test_render_oauth_link_requires_console() -> None:
    import inspect

    with pytest.raises(TypeError):
        inspect.signature(render_oauth_link).bind(
            Platform.SWIGGY, "https://mcp.swiggy.com/auth/authorize"
        )


def test_auth_status_offline_not_configured_returns_exit_1_and_json(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path))
    result = runner.invoke(app, ["auth", "status", "--offline", "--json"])
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert len(data) == 2
    assert {row["platform"] for row in data} == {"swiggy", "zomato"}
    assert all(row["status"] == "not_configured" for row in data)


def test_auth_login_success_and_partial_failure_exit_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_service = AsyncMock()
    fake_service.login.side_effect = [
        PlatformAuthReport(
            platform=Platform.SWIGGY,
            status=AuthStatus.CONNECTED,
            mcp_url="https://mcp.swiggy.com/food",
            has_refresh_token=True,
            saved_addresses_count=2,
            address_labels=["Home", "Work"],
            detail="Verified via `get_addresses`.",
        ),
        PlatformAuthReport(
            platform=Platform.ZOMATO,
            status=AuthStatus.REDIRECT_REJECTED,
            mcp_url="https://mcp-server.zomato.com/mcp",
            detail="Server rejected redirect URI.",
        ),
    ]
    monkeypatch.setattr("bhookh.cli.auth_cmd.get_auth_service", lambda: fake_service)

    result = runner.invoke(app, ["auth", "login", "all", "--no-browser"])
    assert result.exit_code == 1
    assert "Swiggy Food" in result.stdout
    assert "Zomato" in result.stdout
    assert "Redirect Rejected" in result.stdout
    assert callable(fake_service.login.call_args_list[0].kwargs["on_auth_url"])


def test_auth_refresh_and_logout_exit_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_service = AsyncMock()
    fake_service.refresh.return_value = PlatformAuthReport(
        platform=Platform.SWIGGY,
        status=AuthStatus.CONNECTED,
        mcp_url="https://mcp.swiggy.com/food",
        has_refresh_token=True,
        detail="Access token refreshed successfully.",
    )
    fake_service.logout.return_value = PlatformAuthReport(
        platform=Platform.SWIGGY,
        status=AuthStatus.NOT_CONFIGURED,
        mcp_url="https://mcp.swiggy.com/food",
        detail="Local credentials cleared.",
    )
    monkeypatch.setattr("bhookh.cli.auth_cmd.get_auth_service", lambda: fake_service)

    refresh_res = runner.invoke(app, ["auth", "refresh", "swiggy"])
    assert refresh_res.exit_code == 0
    assert "Connected" in refresh_res.stdout

    logout_res = runner.invoke(app, ["auth", "logout", "swiggy"])
    assert logout_res.exit_code == 0
    assert "Local credentials cleared" in logout_res.stdout


def test_addresses_cli_table_json_and_partial_availability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sw_loc = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="sw-1",
        label="Friends and Family",
        formatted_address="Flat 1203, Lodha Belmondo, Pune",
        building_or_society="Lodha Belmondo",
        is_default=True,
    )
    fake_service = AsyncMock()
    fake_service.status.return_value = [
        PlatformAuthReport(
            platform=Platform.SWIGGY,
            status=AuthStatus.CONNECTED,
            mcp_url="https://mcp.swiggy.com/food",
            has_refresh_token=True,
            saved_addresses_count=1,
            address_labels=[sw_loc.display_name],
            addresses=[sw_loc],
            detail="Verified via `get_addresses`.",
        ),
        PlatformAuthReport(
            platform=Platform.ZOMATO,
            status=AuthStatus.NOT_CONFIGURED,
            mcp_url="https://mcp-server.zomato.com/mcp",
            detail="Not logged in. Run `bhookh auth login zomato`.",
        ),
    ]
    monkeypatch.setattr("bhookh.cli.auth_cmd.get_auth_service", lambda: fake_service)

    table_res = runner.invoke(app, ["addresses"], env={"COLUMNS": "160"})
    assert table_res.exit_code == 0
    assert "Badge" in table_res.stdout
    assert sw_loc.badge in table_res.stdout
    assert "Lodha Belmondo" in table_res.stdout
    assert "Swiggy Food" in table_res.stdout
    assert "--swiggy-address" in table_res.stdout
    assert "--zomato-address" in table_res.stdout
    assert "bhookh auth login zomato" in table_res.stdout

    json_res = runner.invoke(app, ["addresses", "--json"])
    assert json_res.exit_code == 0
    payload = json.loads(json_res.stdout)
    assert len(payload["swiggy"]) == 1
    assert payload["swiggy"][0]["building_or_society"] == "Lodha Belmondo"
    assert payload["swiggy"][0]["display_name"] == "Friends and Family — Lodha Belmondo"
    assert payload["swiggy"][0]["badge"] == sw_loc.badge
    assert payload["swiggy"][0]["has_native_id"] is True
    assert payload["zomato"] == []

    # When no platform is connected, exit code must be 1
    fake_service.status.return_value = [
        PlatformAuthReport(
            platform=Platform.SWIGGY,
            status=AuthStatus.NOT_CONFIGURED,
            mcp_url="https://mcp.swiggy.com/food",
        ),
        PlatformAuthReport(
            platform=Platform.ZOMATO,
            status=AuthStatus.NOT_CONFIGURED,
            mcp_url="https://mcp-server.zomato.com/mcp",
        ),
    ]
    fail_res = runner.invoke(app, ["addresses"])
    assert fail_res.exit_code == 1


def test_auth_status_disambiguated_labels_and_structured_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loc = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="sw-1",
        label="Home",
        formatted_address="Flat 404, Prestige Shantiniketan, Bengaluru",
        building_or_society="Prestige Shantiniketan",
        is_default=True,
    )
    fake_service = AsyncMock()
    fake_service.status.return_value = [
        PlatformAuthReport(
            platform=Platform.SWIGGY,
            status=AuthStatus.CONNECTED,
            mcp_url="https://mcp.swiggy.com/food",
            has_refresh_token=True,
            saved_addresses_count=1,
            address_labels=[loc.display_name],
            addresses=[loc],
            detail="Verified via `get_addresses`.",
        ),
        PlatformAuthReport(
            platform=Platform.ZOMATO,
            status=AuthStatus.CONNECTED,
            mcp_url="https://mcp-server.zomato.com/mcp",
            has_refresh_token=True,
            saved_addresses_count=1,
            address_labels=["Other — Prestige Shantiniketan"],
            addresses=[
                DeliveryLocation(
                    platform=Platform.ZOMATO,
                    address_id="zm-1",
                    label="Other",
                    formatted_address="Prestige Shantiniketan, Whitefield, Bengaluru",
                    building_or_society="Prestige Shantiniketan",
                    is_default=True,
                )
            ],
            detail="Verified via `get_saved_addresses_for_user`.",
        ),
    ]
    monkeypatch.setattr("bhookh.cli.auth_cmd.get_auth_service", lambda: fake_service)

    json_res = runner.invoke(app, ["auth", "status", "--json"])
    assert json_res.exit_code == 0
    rows = json.loads(json_res.stdout)
    assert rows[0]["address_labels"] == ["Home — Prestige Shantiniketan"]
    assert rows[0]["addresses"][0]["building_or_society"] == "Prestige Shantiniketan"
    assert rows[1]["address_labels"] == ["Other — Prestige Shantiniketan"]


@pytest.mark.use_real_dotenv
def test_auth_status_loads_config_dir_from_dotenv(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("CONFIG_DIR", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    cfg_dir = tmp_path / "dotenv-cfg"
    (tmp_path / ".env").write_text(f"CONFIG_DIR={cfg_dir}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["auth", "status", "--offline", "--json"])
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert len(data) == 2
    assert all(row["status"] == "not_configured" for row in data)
    from bhookh.config import get_settings

    assert get_settings().config_dir == cfg_dir
