"""In-memory session cache for Swiggy Food and Zomato auth status and addresses."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Protocol

from bhookh.auth.models import AuthStatus, Platform, PlatformAuthReport
from bhookh.auth.service import AuthService
from bhookh.web.models import PlatformStatusSummary, StatusResponse


class StatusProvider(Protocol):
    """Minimal structural protocol satisfied by ``AuthService``."""

    async def status(
        self,
        platforms: list[Platform] | None = None,
        *,
        offline: bool = False,
    ) -> list[PlatformAuthReport]:
        """Return authentication reports for the requested platforms.

        Args:
            platforms: Platforms to inspect, or ``None`` for defaults.
            offline: Whether to skip live network checks.

        Returns:
            List of ``PlatformAuthReport`` instances.
        """
        ...


def _build_status_response(
    reports: list[PlatformAuthReport],
    *,
    fetched_at: datetime,
    cached: bool,
) -> StatusResponse:
    """Convert raw auth reports into a sanitized ``StatusResponse``.

    Args:
        reports: Platform auth reports from the status provider.
        fetched_at: UTC timestamp when the live fetch completed.
        cached: Whether this response represents a cache hit.

    Returns:
        Sanitized ``StatusResponse``.
    """
    summaries = [PlatformStatusSummary.from_auth_report(r) for r in reports]
    any_connected = any(s.status is AuthStatus.CONNECTED for s in summaries)

    warnings: list[str] = []
    for summary in summaries:
        if summary.status in {AuthStatus.UNREACHABLE, AuthStatus.REDIRECT_REJECTED}:
            reason = summary.detail or summary.status.value
            warnings.append(f"{summary.display_name}: {reason}")

    return StatusResponse(
        platforms=summaries,
        any_connected=any_connected,
        cached=cached,
        last_refreshed_at=fetched_at,
        refresh_warning="; ".join(warnings) if warnings else None,
    )


class SessionStatusCache:
    """Coalescing in-memory cache for platform auth status and saved addresses.

    Loads status lazily on the first ``get_status()`` call and serves cached snapshots
    for all subsequent calls until ``refresh()`` is explicitly invoked.
    """

    def __init__(self, auth_service: StatusProvider | None = None) -> None:
        """Initialize the cache.

        Args:
            auth_service: Optional injectable status provider (defaults to ``AuthService()``).
        """
        self._auth_service: StatusProvider = auth_service or AuthService()
        self._lock = asyncio.Lock()
        self._snapshot: StatusResponse | None = None

    async def get_status(self) -> StatusResponse:
        """Return cached platform status, fetching lazily if not yet loaded.

        Concurrent cold-start callers coalesce onto a single upstream status fetch.

        Returns:
            ``StatusResponse`` with ``cached=False`` for the initial fetch and
            ``cached=True`` on subsequent cache hits.
        """
        if self._snapshot is not None:
            return self._snapshot.model_copy(update={"cached": True})

        async with self._lock:
            if self._snapshot is not None:
                return self._snapshot.model_copy(update={"cached": True})
            return await self._fetch_and_store()

    async def refresh(self) -> StatusResponse:
        """Force a live status and address refresh and update the cache.

        Returns:
            Fresh ``StatusResponse`` with ``cached=False``.
        """
        async with self._lock:
            return await self._fetch_and_store()

    async def _fetch_and_store(self) -> StatusResponse:
        """Execute a live status check and persist the sanitized snapshot.

        Returns:
            Fresh ``StatusResponse`` with ``cached=False``.
        """
        reports = await self._auth_service.status(
            platforms=[Platform.SWIGGY, Platform.ZOMATO],
            offline=False,
        )
        now = datetime.now(tz=UTC)
        response = _build_status_response(reports, fetched_at=now, cached=False)
        self._snapshot = response
        return response
