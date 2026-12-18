"""Authentication service for ``bhookh auth`` login, status, refresh, and logout."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.auth import OAuthToken
from pydantic import ValidationError

from bhookh.auth.callback import (
    CALLBACK_HOST,
    LoopbackCallbackServer,
    OAuthCallbackError,
    prompt_manual_callback,
)
from bhookh.auth.models import (
    AuthStatus,
    DeliveryLocation,
    Platform,
    PlatformAuthReport,
    PlatformEndpointConfig,
    StoredPlatformAuth,
    get_platform_endpoint_config,
)
from bhookh.auth.provider import AuthUrlCallback, build_oauth_provider
from bhookh.auth.storage import FileTokenStorage
from bhookh.config import BhookhSettings, get_settings
from bhookh.mcp.addresses import fetch_saved_addresses
from bhookh.mcp.errors import (
    format_leaf_errors,
    format_rate_limit_message,
    is_rate_limit_error,
    is_unauthorized_error,
    unwrap_exception_leaves,
)

SWIGGY_LOGOUT_URL = "https://mcp.swiggy.com/auth/logout"
_DEFAULT_NON_INTERACTIVE_REDIRECT = f"http://{CALLBACK_HOST}:8765/callback"


def _compute_expires_at(record: StoredPlatformAuth | None) -> datetime | None:
    """Compute approximate UTC token expiry from stored metadata.

    Args:
        record: Stored platform authentication record.

    Returns:
        UTC ``datetime`` when the access token expires, or ``None`` if unknown.
    """
    if record is None or record.tokens is None or record.obtained_at is None:
        return None
    if record.tokens.expires_in is None:
        return None
    return record.obtained_at + timedelta(seconds=record.tokens.expires_in)


def _is_loopback_uri(uri: str) -> bool:
    """Check whether a redirect URI targets localhost or 127.0.0.1.

    Args:
        uri: Redirect URI string.

    Returns:
        ``True`` if the host is ``127.0.0.1`` or ``localhost``.
    """
    parsed = urlparse(uri)
    return parsed.hostname in {"127.0.0.1", "localhost"}


def _is_redirect_rejection(exc: BaseException) -> bool:
    """Heuristically detect OAuth server redirect-URI rejection errors.

    Args:
        exc: Exception raised during OAuth registration or authorization.

    Returns:
        ``True`` if the error indicates a rejected or non-whitelisted redirect URI.
    """
    # OAuth 2.1 DCR and authorization servers surface redirect-URI rejections across
    # varying HTTP/SDK exception types without a uniform error class.
    text = str(exc).lower()
    markers = (
        "redirect_uri",
        "invalid_redirect",
        "whitelist",
        "not allowed redirect",
        "redirect uri",
    )
    return any(marker in text for marker in markers)


async def _verify_session_addresses(
    platform: Platform,
    session: ClientSession,
) -> tuple[int | None, list[str], list[DeliveryLocation], str]:
    """Run a lightweight read-only address listing call to verify MCP connectivity.

    Args:
        platform: Platform whose session is being verified.
        session: Initialized MCP ``ClientSession``.

    Returns:
        Tuple of ``(saved_addresses_count, address_labels, addresses, detail_message)``.
    """
    fetch_result = await fetch_saved_addresses(platform, session)
    if fetch_result.tool_name is None:
        return None, [], [], "Connected (no read-only address tool discovered)."

    labels = [loc.display_name for loc in fetch_result.locations if loc.display_name]
    return (
        len(fetch_result.locations),
        labels,
        fetch_result.locations,
        f"Verified via `{fetch_result.tool_name}`.",
    )


class AuthService:
    """High-level authentication operations for Swiggy Food and Zomato MCP servers."""

    def __init__(
        self,
        settings: BhookhSettings | None = None,
        manual_prompt_fn: Callable[[str], str] = input,
    ) -> None:
        """Initialize the authentication service.

        Args:
            settings: Optional pre-loaded runtime settings.
            manual_prompt_fn: Input prompt function used for ``--manual`` callback paste.
        """
        self._settings = settings or get_settings()
        self._manual_prompt_fn = manual_prompt_fn

    def _endpoint_config(self, platform: Platform) -> PlatformEndpointConfig:
        """Resolve endpoint configuration for a platform.

        Args:
            platform: Target platform.

        Returns:
            ``PlatformEndpointConfig`` for the platform.
        """
        return get_platform_endpoint_config(platform, settings=self._settings)

    def _storage(
        self,
        platform: Platform,
        redirect_uri_used: str | None = None,
    ) -> FileTokenStorage:
        """Construct a ``FileTokenStorage`` scoped to a platform.

        Args:
            platform: Target platform.
            redirect_uri_used: Optional redirect URI to record on writes.

        Returns:
            Configured ``FileTokenStorage`` instance.
        """
        config = self._endpoint_config(platform)
        return FileTokenStorage(
            platform=platform,
            server_url=str(config.mcp_url),
            tokens_path=self._settings.tokens_path,
            redirect_uri_used=redirect_uri_used,
        )

    async def login(
        self,
        platform: Platform,
        *,
        open_browser: bool = True,
        redirect_uri: str | None = None,
        manual: bool = False,
        port: int | None = None,
        skip_verify: bool = False,
        on_auth_url: AuthUrlCallback | None = None,
    ) -> PlatformAuthReport:
        """Run the interactive OAuth 2.1 + PKCE login workflow for a platform.

        Args:
            platform: Platform to authenticate.
            open_browser: Whether to auto-launch the system browser.
            redirect_uri: Optional custom OAuth redirect URI override.
            manual: If ``True``, prompt for pasted redirect URL instead of loopback server.
            port: Optional fixed loopback port when using the local callback server.
            skip_verify: If ``True``, skip the post-login read-only address verification call.
            on_auth_url: Optional callback invoked with the authorization URL.

        Returns:
            ``PlatformAuthReport`` summarizing authentication and verification status.
        """
        config = self._endpoint_config(platform)
        effective_redirect_override = redirect_uri or config.redirect_uri_override
        use_manual = manual or (
            effective_redirect_override is not None
            and not _is_loopback_uri(effective_redirect_override)
        )

        server: LoopbackCallbackServer | None = None
        if not use_manual:
            server = LoopbackCallbackServer(port=port)
            await server.start()
            chosen_redirect_uri = effective_redirect_override or server.redirect_uri
        else:
            chosen_redirect_uri = effective_redirect_override or _DEFAULT_NON_INTERACTIVE_REDIRECT

        storage = self._storage(platform, redirect_uri_used=chosen_redirect_uri)

        async def _callback_handler() -> tuple[str, str | None]:
            if server is not None:
                res = await server.wait_for_callback()
                return res.code, res.state
            res = await prompt_manual_callback(self._manual_prompt_fn)
            return res.code, res.state

        provider = build_oauth_provider(
            platform=platform,
            endpoint_config=config,
            storage=storage,
            redirect_uri=chosen_redirect_uri,
            open_browser=open_browser,
            callback_handler=_callback_handler,
            on_auth_url=on_auth_url,
            interactive=True,
        )

        try:
            async with (
                httpx.AsyncClient(
                    auth=provider,
                    timeout=httpx.Timeout(30.0, read=300.0),
                ) as http_client,
                streamable_http_client(
                    str(config.mcp_url),
                    http_client=http_client,
                ) as (read_stream, write_stream, _),
                ClientSession(read_stream, write_stream) as session,
            ):
                await session.initialize()
                saved_count: int | None = None
                labels: list[str] = []
                locations: list[DeliveryLocation] = []
                detail = "Authenticated successfully."
                if not skip_verify:
                    saved_count, labels, locations, detail = await _verify_session_addresses(
                        platform, session
                    )

            record = await storage.get_record()
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.CONNECTED,
                mcp_url=str(config.mcp_url),
                has_refresh_token=bool(record and record.tokens and record.tokens.refresh_token),
                expires_at=_compute_expires_at(record),
                saved_addresses_count=saved_count,
                address_labels=labels,
                addresses=locations,
                detail=detail,
            )
        # MCP Streamable HTTP / OAuth client raises heterogeneous SDK and TaskGroup errors;
        # unwrap and classify at the login boundary to return an actionable report.
        except Exception as exc:
            leaves = unwrap_exception_leaves(exc) or [exc]
            for leaf in leaves:
                if isinstance(leaf, OAuthCallbackError):
                    return PlatformAuthReport(
                        platform=platform,
                        status=AuthStatus.EXPIRED,
                        mcp_url=str(config.mcp_url),
                        detail=str(leaf),
                    )
            if any(_is_redirect_rejection(leaf) for leaf in leaves):
                hint = (
                    f"Server rejected redirect URI '{chosen_redirect_uri}'. "
                    f"Retry with: bhookh auth login {platform.value} "
                    "--redirect-uri <whitelisted-uri> --manual"
                )
                return PlatformAuthReport(
                    platform=platform,
                    status=AuthStatus.REDIRECT_REJECTED,
                    mcp_url=str(config.mcp_url),
                    detail=hint,
                )
            if is_rate_limit_error(leaves):
                return PlatformAuthReport(
                    platform=platform,
                    status=AuthStatus.UNREACHABLE,
                    mcp_url=str(config.mcp_url),
                    detail=format_rate_limit_message(platform),
                )
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.UNREACHABLE,
                mcp_url=str(config.mcp_url),
                detail=f"Authentication failed: {format_leaf_errors(leaves)}",
            )
        finally:
            if server is not None:
                await server.stop()

    async def status(
        self,
        platforms: list[Platform] | None = None,
        *,
        offline: bool = False,
    ) -> list[PlatformAuthReport]:
        """Check authentication status for one or more platforms.

        Args:
            platforms: Platforms to inspect (defaults to Swiggy and Zomato).
            offline: If ``True``, inspect ``tokens.json`` locally without network calls.

        Returns:
            List of ``PlatformAuthReport`` instances in requested order.
        """
        targets = platforms or [Platform.SWIGGY, Platform.ZOMATO]
        reports: list[PlatformAuthReport] = []
        for platform in targets:
            reports.append(await self._status_one(platform, offline=offline))
        return reports

    async def _status_one(self, platform: Platform, *, offline: bool) -> PlatformAuthReport:
        """Check status for a single platform.

        Args:
            platform: Platform to check.
            offline: Whether to skip live MCP verification.

        Returns:
            ``PlatformAuthReport`` for the platform.
        """
        config = self._endpoint_config(platform)
        storage = self._storage(platform)
        record = await storage.get_record()

        if record is None or record.tokens is None:
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.NOT_CONFIGURED,
                mcp_url=str(config.mcp_url),
                has_refresh_token=False,
                detail=f"Not logged in. Run `bhookh auth login {platform.value}`.",
            )

        expires_at = _compute_expires_at(record)
        has_refresh = bool(record.tokens.refresh_token)
        now = datetime.now(tz=UTC)

        if offline:
            if expires_at is not None and expires_at <= now and not has_refresh:
                return PlatformAuthReport(
                    platform=platform,
                    status=AuthStatus.EXPIRED,
                    mcp_url=str(config.mcp_url),
                    has_refresh_token=False,
                    expires_at=expires_at,
                    detail=f"Access token expired. Run `bhookh auth login {platform.value}`.",
                )
            detail = "Local token present (offline check)."
            if expires_at is not None and expires_at <= now and has_refresh:
                detail = "Access token expired; refresh token available."
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.CONNECTED,
                mcp_url=str(config.mcp_url),
                has_refresh_token=has_refresh,
                expires_at=expires_at,
                detail=detail,
            )

        redirect_uri = record.redirect_uri_used or _DEFAULT_NON_INTERACTIVE_REDIRECT
        provider = build_oauth_provider(
            platform=platform,
            endpoint_config=config,
            storage=storage,
            redirect_uri=redirect_uri,
            open_browser=False,
            interactive=False,
        )

        try:
            async with (
                httpx.AsyncClient(
                    auth=provider,
                    timeout=httpx.Timeout(20.0, read=60.0),
                ) as http_client,
                streamable_http_client(
                    str(config.mcp_url),
                    http_client=http_client,
                ) as (read_stream, write_stream, _),
                ClientSession(read_stream, write_stream) as session,
            ):
                await session.initialize()
                saved_count, labels, locations, detail = await _verify_session_addresses(
                    platform, session
                )

            updated = await storage.get_record()
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.CONNECTED,
                mcp_url=str(config.mcp_url),
                has_refresh_token=bool(updated and updated.tokens and updated.tokens.refresh_token),
                expires_at=_compute_expires_at(updated),
                saved_addresses_count=saved_count,
                address_labels=labels,
                addresses=locations,
                detail=detail,
            )
        # MCP Streamable HTTP client wraps transport/auth errors inside TaskGroup;
        # unwrap and classify at the status-check boundary to keep per-platform isolation.
        except Exception as exc:
            leaves = unwrap_exception_leaves(exc) or [exc]
            if is_unauthorized_error(leaves):
                return PlatformAuthReport(
                    platform=platform,
                    status=AuthStatus.EXPIRED,
                    mcp_url=str(config.mcp_url),
                    has_refresh_token=has_refresh,
                    expires_at=expires_at,
                    detail=f"Session expired. Run `bhookh auth login {platform.value}`.",
                )
            if is_rate_limit_error(leaves):
                return PlatformAuthReport(
                    platform=platform,
                    status=AuthStatus.UNREACHABLE,
                    mcp_url=str(config.mcp_url),
                    has_refresh_token=has_refresh,
                    expires_at=expires_at,
                    detail=format_rate_limit_message(platform),
                )
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.UNREACHABLE,
                mcp_url=str(config.mcp_url),
                has_refresh_token=has_refresh,
                expires_at=expires_at,
                detail=f"Connection error: {format_leaf_errors(leaves)}",
            )

    async def refresh(self, platform: Platform) -> PlatformAuthReport:
        """Force an OAuth refresh-token exchange without opening a browser.

        Args:
            platform: Platform whose access token should be refreshed.

        Returns:
            ``PlatformAuthReport`` reflecting whether the refresh succeeded.
        """
        config = self._endpoint_config(platform)
        storage = self._storage(platform)
        record = await storage.get_record()

        if record is None or record.tokens is None or not record.tokens.refresh_token:
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.EXPIRED if record is not None else AuthStatus.NOT_CONFIGURED,
                mcp_url=str(config.mcp_url),
                has_refresh_token=False,
                detail=f"No refresh token stored. Run `bhookh auth login {platform.value}`.",
            )

        parsed_url = urlparse(str(config.mcp_url))
        metadata_url = (
            f"{parsed_url.scheme}://{parsed_url.netloc}/.well-known/oauth-authorization-server"
        )

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(20.0)) as client:
                meta_resp = await client.get(metadata_url)
                meta_resp.raise_for_status()
                token_endpoint = meta_resp.json().get("token_endpoint")
                if not isinstance(token_endpoint, str) or not token_endpoint:
                    return PlatformAuthReport(
                        platform=platform,
                        status=AuthStatus.UNREACHABLE,
                        mcp_url=str(config.mcp_url),
                        has_refresh_token=True,
                        detail="Authorization server metadata missing 'token_endpoint'.",
                    )

                form_data: dict[str, str] = {
                    "grant_type": "refresh_token",
                    "refresh_token": record.tokens.refresh_token,
                }
                if record.client_info is not None:
                    if record.client_info.client_id:
                        form_data["client_id"] = record.client_info.client_id
                    if record.client_info.client_secret:
                        form_data["client_secret"] = record.client_info.client_secret

                token_resp = await client.post(token_endpoint, data=form_data)
                if token_resp.status_code in {400, 401}:
                    return PlatformAuthReport(
                        platform=platform,
                        status=AuthStatus.EXPIRED,
                        mcp_url=str(config.mcp_url),
                        has_refresh_token=True,
                        detail=(
                            f"Refresh token rejected ({token_resp.status_code}). "
                            f"Run `bhookh auth login {platform.value}`."
                        ),
                    )
                token_resp.raise_for_status()
                payload = token_resp.json()
                if "refresh_token" not in payload and record.tokens.refresh_token:
                    payload["refresh_token"] = record.tokens.refresh_token
                new_tokens = OAuthToken.model_validate(payload)
                await storage.set_tokens(new_tokens)

            updated = await storage.get_record()
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.CONNECTED,
                mcp_url=str(config.mcp_url),
                has_refresh_token=bool(updated and updated.tokens and updated.tokens.refresh_token),
                expires_at=_compute_expires_at(updated),
                detail="Access token refreshed successfully.",
            )
        except (httpx.HTTPError, ValidationError, ValueError) as exc:
            if is_rate_limit_error([exc]):
                return PlatformAuthReport(
                    platform=platform,
                    status=AuthStatus.UNREACHABLE,
                    mcp_url=str(config.mcp_url),
                    has_refresh_token=True,
                    detail=format_rate_limit_message(platform),
                )
            return PlatformAuthReport(
                platform=platform,
                status=AuthStatus.UNREACHABLE,
                mcp_url=str(config.mcp_url),
                has_refresh_token=True,
                detail=f"Refresh failed: {exc}",
            )

    async def logout(self, platform: Platform) -> PlatformAuthReport:
        """Clear local credentials and invoke server-side revocation where supported.

        Args:
            platform: Platform to disconnect.

        Returns:
            ``PlatformAuthReport`` with ``NOT_CONFIGURED`` status.
        """
        config = self._endpoint_config(platform)
        storage = self._storage(platform)
        record = await storage.get_record()

        if (
            platform is Platform.SWIGGY
            and record is not None
            and record.tokens is not None
            and record.tokens.access_token
        ):
            # Best-effort server-side revocation: ignore network/HTTP errors so local
            # credentials are still cleared even when offline or the token is already expired.
            with contextlib.suppress(httpx.HTTPError):
                async with httpx.AsyncClient(timeout=httpx.Timeout(10.0)) as client:
                    await client.post(
                        SWIGGY_LOGOUT_URL,
                        headers={"Authorization": f"Bearer {record.tokens.access_token}"},
                    )

        removed = await storage.clear()
        detail = (
            "Local credentials cleared."
            if removed
            else "No stored credentials found (already logged out)."
        )
        return PlatformAuthReport(
            platform=platform,
            status=AuthStatus.NOT_CONFIGURED,
            mcp_url=str(config.mcp_url),
            has_refresh_token=False,
            detail=detail,
        )
