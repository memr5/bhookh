"""Unit tests for in-memory SessionStatusCache."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from bhookh.auth.models import AuthStatus, DeliveryLocation, Platform, PlatformAuthReport
from bhookh.web.cache import SessionStatusCache


class _FakeAuthService:
    def __init__(self, responses: list[list[PlatformAuthReport]], delay_s: float = 0.0) -> None:
        self._responses = list(responses)
        self._delay_s = delay_s
        self.calls = 0

    async def status(
        self,
        platforms: list[Platform],
        *,
        offline: bool,
    ) -> list[PlatformAuthReport]:
        del platforms, offline
        self.calls += 1
        if self._delay_s > 0:
            await asyncio.sleep(self._delay_s)
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]


def _make_report(
    platform: Platform,
    status: AuthStatus,
    *,
    detail: str | None = None,
    addresses: list[DeliveryLocation] | None = None,
) -> PlatformAuthReport:
    return PlatformAuthReport(
        platform=platform,
        status=status,
        mcp_url=f"https://mcp.{platform.value}.example/mcp",
        has_refresh_token=status is AuthStatus.CONNECTED,
        expires_at=datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
        if status is AuthStatus.CONNECTED
        else None,
        saved_addresses_count=len(addresses) if addresses is not None else None,
        addresses=addresses or [],
        detail=detail,
    )


async def test_get_lazy_loads_once_then_returns_cached_snapshot() -> None:
    loc = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="a1",
        label="Home",
        formatted_address="Whitefield",
        is_default=True,
    )
    fake = _FakeAuthService(
        [
            [
                _make_report(
                    Platform.SWIGGY,
                    AuthStatus.CONNECTED,
                    detail="Verified via `get_addresses`.",
                    addresses=[loc],
                ),
                _make_report(
                    Platform.ZOMATO,
                    AuthStatus.NOT_CONFIGURED,
                    detail="Not authenticated yet.",
                ),
            ]
        ]
    )
    cache = SessionStatusCache(auth_service=fake)

    first = await cache.get_status()
    assert fake.calls == 1
    assert first.cached is False
    assert first.any_connected is True
    assert first.last_refreshed_at is not None
    assert [p.platform for p in first.platforms] == [Platform.SWIGGY, Platform.ZOMATO]
    assert first.platforms[0].addresses == [loc]
    assert first.platforms[1].login_command == "bhookh auth login zomato"

    second = await cache.get_status()
    assert fake.calls == 1
    assert second.cached is True
    assert second.last_refreshed_at == first.last_refreshed_at


async def test_concurrent_get_status_coalesces_single_upstream_fetch() -> None:
    fake = _FakeAuthService(
        [
            [
                _make_report(Platform.SWIGGY, AuthStatus.CONNECTED),
                _make_report(Platform.ZOMATO, AuthStatus.CONNECTED),
            ]
        ],
        delay_s=0.05,
    )
    cache = SessionStatusCache(auth_service=fake)

    results = await asyncio.gather(*(cache.get_status() for _ in range(5)))
    assert fake.calls == 1
    assert sum(1 for r in results if not r.cached) == 1
    assert sum(1 for r in results if r.cached) == 4


async def test_refresh_fetches_fresh_data_and_preserves_warning_on_partial_failure() -> None:
    loc = DeliveryLocation(
        platform=Platform.SWIGGY,
        address_id="a1",
        label="Work",
        formatted_address="Embassy TechVillage",
    )
    fake = _FakeAuthService(
        [
            [
                _make_report(Platform.SWIGGY, AuthStatus.CONNECTED, addresses=[loc]),
                _make_report(Platform.ZOMATO, AuthStatus.CONNECTED),
            ],
            [
                _make_report(Platform.SWIGGY, AuthStatus.CONNECTED, addresses=[loc]),
                _make_report(
                    Platform.ZOMATO,
                    AuthStatus.UNREACHABLE,
                    detail="Rate limit reached (HTTP 429). Wait 60s and retry.",
                ),
            ],
        ]
    )
    cache = SessionStatusCache(auth_service=fake)

    initial = await cache.get_status()
    assert fake.calls == 1
    assert initial.cached is False
    assert initial.refresh_warning is None

    refreshed = await cache.refresh()
    assert fake.calls == 2
    assert refreshed.cached is False
    assert refreshed.any_connected is True
    assert refreshed.refresh_warning is not None
    assert "Zomato" in refreshed.refresh_warning
    assert "429" in refreshed.refresh_warning
    assert refreshed.platforms[0].addresses == [loc]


async def test_zero_authenticated_platforms_sets_any_connected_false() -> None:
    fake = _FakeAuthService(
        [
            [
                _make_report(Platform.SWIGGY, AuthStatus.NOT_CONFIGURED, detail="Not logged in."),
                _make_report(Platform.ZOMATO, AuthStatus.EXPIRED, detail="Expired."),
            ]
        ]
    )
    cache = SessionStatusCache(auth_service=fake)

    status = await cache.get_status()
    assert status.any_connected is False
    assert status.platforms[0].login_command == "bhookh auth login swiggy"
    assert status.platforms[1].login_command == "bhookh auth login zomato"


def test_session_status_cache_requires_auth_service() -> None:
    import inspect

    with pytest.raises(TypeError):
        inspect.signature(SessionStatusCache).bind()
