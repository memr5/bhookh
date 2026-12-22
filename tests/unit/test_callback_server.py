"""Unit tests for loopback OAuth callback server and manual redirect URL parser."""

from __future__ import annotations

import asyncio
import inspect

import httpx
import pytest

from bhookh.auth.callback import (
    LoopbackCallbackServer,
    OAuthCallbackError,
    parse_redirect_url,
    prompt_manual_callback,
)


def test_parse_redirect_url_extracts_code_state_iss() -> None:
    url = "https://claude.ai/api/mcp/auth_callback?code=abc123&state=xyz789&iss=https%3A%2F%2Fmcp-server.zomato.com%2F"
    result = parse_redirect_url(url)
    assert result.code == "abc123"
    assert result.state == "xyz789"
    assert result.iss == "https://mcp-server.zomato.com/"


def test_parse_redirect_url_raises_on_error_or_missing_code() -> None:
    with pytest.raises(OAuthCallbackError, match="access_denied"):
        parse_redirect_url(
            "http://127.0.0.1:8765/callback?error=access_denied&error_description=User+cancelled"
        )

    with pytest.raises(OAuthCallbackError, match="code"):
        parse_redirect_url("http://127.0.0.1:8765/callback?state=only-state")

    with pytest.raises(OAuthCallbackError, match="empty"):
        parse_redirect_url("   ")


@pytest.mark.asyncio
async def test_loopback_callback_server_captures_code_and_state() -> None:
    async with LoopbackCallbackServer() as server:
        assert server.redirect_uri.startswith("http://127.0.0.1:")
        assert server.redirect_uri.endswith("/callback")

        async def _send_callback() -> httpx.Response:
            async with httpx.AsyncClient() as client:
                return await client.get(f"{server.redirect_uri}?code=live_code_42&state=st_99")

        wait_task = asyncio.create_task(server.wait_for_callback(timeout=5.0))
        response = await _send_callback()
        callback_result = await wait_task

        assert response.status_code == 200
        assert callback_result.code == "live_code_42"
        assert callback_result.state == "st_99"


@pytest.mark.asyncio
async def test_prompt_manual_callback_parses_pasted_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "builtins.input",
        lambda _: "https://vscode.dev/redirect?code=manual_code&state=manual_state",
    )
    result = await prompt_manual_callback()
    assert result.code == "manual_code"
    assert result.state == "manual_state"


def test_loopback_callback_server_signature_contract() -> None:
    init_params = inspect.signature(LoopbackCallbackServer.__init__).parameters
    assert "path" not in init_params
    assert "port" in init_params
    assert init_params["port"].default is None

    wait_params = inspect.signature(LoopbackCallbackServer.wait_for_callback).parameters
    assert "timeout" in wait_params
    assert wait_params["timeout"].default == 300.0
