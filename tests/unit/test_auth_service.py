"""Unit tests for AuthService exception unwrapping and HTTP 429/401 classification."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
from mcp.shared.auth import OAuthToken

from bhookh.auth.callback import OAuthCallbackError
from bhookh.auth.models import AuthStatus, Platform
from bhookh.auth.provider import AuthRequiredError
from bhookh.auth.service import AuthService
from bhookh.auth.storage import FileTokenStorage
from bhookh.config import BhookhSettings


def _http_status_error(status_code: int) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "https://mcp.swiggy.com/food")
    resp = httpx.Response(status_code, request=req)
    return httpx.HTTPStatusError(f"Client error '{status_code}'", request=req, response=resp)


async def _seed_swiggy_token(tmp_path: Path) -> BhookhSettings:
    settings = BhookhSettings(config_dir=tmp_path)
    storage = FileTokenStorage(
        platform=Platform.SWIGGY,
        server_url="https://mcp.swiggy.com/food",
        tokens_path=settings.tokens_path,
        redirect_uri_used="http://127.0.0.1:8765/callback",
    )
    await storage.set_tokens(OAuthToken(access_token="tok-123", token_type="Bearer"))
    return settings


def _failing_streamable_client(exc: BaseException) -> Any:
    @asynccontextmanager
    async def _cm(*args: Any, **kwargs: Any) -> AsyncGenerator[Any]:
        raise exc
        yield  # pragma: no cover

    return _cm


@pytest.mark.asyncio
async def test_auth_status_unwraps_taskgroup_429_rate_limit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = await _seed_swiggy_token(tmp_path)
    wrapped_429 = ExceptionGroup(
        "unhandled errors in a TaskGroup (1 sub-exception)",
        [_http_status_error(429)],
    )
    monkeypatch.setattr(
        "bhookh.auth.service.streamable_http_client",
        _failing_streamable_client(wrapped_429),
    )

    service = AuthService(settings=settings)
    reports = await service.status([Platform.SWIGGY], offline=False)
    report = reports[0]

    assert report.status is AuthStatus.UNREACHABLE
    assert report.detail is not None
    assert "429" in report.detail
    assert "Rate limited" in report.detail
    assert "TaskGroup" not in report.detail


@pytest.mark.asyncio
async def test_auth_status_unwraps_taskgroup_401_and_auth_required_as_expired(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = await _seed_swiggy_token(tmp_path)

    for exc in (
        ExceptionGroup("TaskGroup", [_http_status_error(401)]),
        ExceptionGroup("TaskGroup", [AuthRequiredError("token rejected")]),
    ):
        monkeypatch.setattr(
            "bhookh.auth.service.streamable_http_client",
            _failing_streamable_client(exc),
        )
        service = AuthService(settings=settings)
        report = (await service.status([Platform.SWIGGY], offline=False))[0]
        assert report.status is AuthStatus.EXPIRED
        assert report.detail is not None
        assert "bhookh auth login swiggy" in report.detail
        assert "TaskGroup" not in report.detail


@pytest.mark.asyncio
async def test_auth_status_unwraps_generic_connection_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = await _seed_swiggy_token(tmp_path)
    wrapped = ExceptionGroup("TaskGroup", [RuntimeError("DNS lookup failed")])
    monkeypatch.setattr(
        "bhookh.auth.service.streamable_http_client",
        _failing_streamable_client(wrapped),
    )

    service = AuthService(settings=settings)
    report = (await service.status([Platform.SWIGGY], offline=False))[0]

    assert report.status is AuthStatus.UNREACHABLE
    assert report.detail is not None
    assert "DNS lookup failed" in report.detail
    assert "TaskGroup" not in report.detail


@pytest.mark.asyncio
async def test_auth_login_unwraps_taskgroup_429_callback_and_redirect_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = BhookhSettings(config_dir=tmp_path)
    service = AuthService(settings=settings, manual_prompt_fn=lambda _: "")

    # 1) Wrapped HTTP 429
    monkeypatch.setattr(
        "bhookh.auth.service.streamable_http_client",
        _failing_streamable_client(ExceptionGroup("TaskGroup", [_http_status_error(429)])),
    )
    res_429 = await service.login(Platform.SWIGGY, open_browser=False, manual=True)
    assert res_429.status is AuthStatus.UNREACHABLE
    assert res_429.detail is not None
    assert "429" in res_429.detail
    assert "TaskGroup" not in res_429.detail

    # 2) Wrapped OAuthCallbackError
    monkeypatch.setattr(
        "bhookh.auth.service.streamable_http_client",
        _failing_streamable_client(
            ExceptionGroup("TaskGroup", [OAuthCallbackError("Timed out waiting for callback")])
        ),
    )
    res_cb = await service.login(Platform.SWIGGY, open_browser=False, manual=True)
    assert res_cb.status is AuthStatus.EXPIRED
    assert res_cb.detail == "Timed out waiting for callback"

    # 3) Wrapped redirect URI rejection
    monkeypatch.setattr(
        "bhookh.auth.service.streamable_http_client",
        _failing_streamable_client(
            ExceptionGroup("TaskGroup", [RuntimeError("invalid_redirect_uri: not whitelisted")])
        ),
    )
    res_redir = await service.login(Platform.SWIGGY, open_browser=False, manual=True)
    assert res_redir.status is AuthStatus.REDIRECT_REJECTED
    assert res_redir.detail is not None
    assert "--redirect-uri" in res_redir.detail
