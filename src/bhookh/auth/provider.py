"""Factory for ``mcp.client.auth.OAuthClientProvider``."""

from __future__ import annotations

import asyncio
import webbrowser
from collections.abc import Awaitable, Callable

from mcp.client.auth import OAuthClientProvider
from mcp.shared.auth import OAuthClientMetadata
from pydantic import AnyUrl

from bhookh.auth.models import Platform, PlatformEndpointConfig
from bhookh.auth.storage import FileTokenStorage

AuthUrlCallback = Callable[[str], None]
CallbackHandler = Callable[[], Awaitable[tuple[str, str | None]]]

_OAUTH_TIMEOUT_SECONDS = 300.0


class AuthRequiredError(RuntimeError):
    """Raised when an interactive OAuth login is required during a non-interactive call."""


def _build_client_metadata(
    endpoint_config: PlatformEndpointConfig,
    redirect_uri: str,
) -> OAuthClientMetadata:
    """Build OAuth 2.1 client metadata for dynamic client registration.

    Args:
        endpoint_config: Endpoint configuration with default scopes.
        redirect_uri: OAuth redirect URI registered via RFC 7591 DCR.

    Returns:
        Configured ``OAuthClientMetadata`` instance.
    """
    scope_str = " ".join(endpoint_config.default_scopes) if endpoint_config.default_scopes else None
    return OAuthClientMetadata(
        client_name="bhookh",
        redirect_uris=[AnyUrl(redirect_uri)],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        scope=scope_str,
    )


def build_interactive_oauth_provider(
    platform: Platform,
    endpoint_config: PlatformEndpointConfig,
    storage: FileTokenStorage,
    redirect_uri: str,
    *,
    callback_handler: CallbackHandler,
    on_auth_url: AuthUrlCallback,
    open_browser: bool,
) -> OAuthClientProvider:
    """Create an interactive ``OAuthClientProvider`` for browser-based OAuth login.

    Args:
        platform: Target platform (Swiggy Food or Zomato).
        endpoint_config: Endpoint configuration with MCP URL and scopes.
        storage: Token storage adapter backed by ``tokens.json``.
        redirect_uri: OAuth redirect URI registered via RFC 7591 DCR.
        callback_handler: Async callable returning ``(authorization_code, state)``.
        on_auth_url: Callback invoked with the authorization URL for presentation.
        open_browser: Whether to call ``webbrowser.open`` in addition to invoking ``on_auth_url``.

    Returns:
        Configured ``OAuthClientProvider`` ready to attach as ``httpx.AsyncClient(auth=...)``.
    """
    _ = platform
    client_metadata = _build_client_metadata(endpoint_config, redirect_uri)

    async def _redirect_handler(authorization_url: str) -> None:
        on_auth_url(authorization_url)
        if open_browser:
            await asyncio.to_thread(webbrowser.open, authorization_url)

    return OAuthClientProvider(
        server_url=str(endpoint_config.mcp_url),
        client_metadata=client_metadata,
        storage=storage,
        redirect_handler=_redirect_handler,
        callback_handler=callback_handler,
        timeout=_OAUTH_TIMEOUT_SECONDS,
    )


def build_non_interactive_oauth_provider(
    platform: Platform,
    endpoint_config: PlatformEndpointConfig,
    storage: FileTokenStorage,
    redirect_uri: str,
) -> OAuthClientProvider:
    """Create a non-interactive ``OAuthClientProvider`` that refuses browser login.

    Args:
        platform: Target platform (Swiggy Food or Zomato).
        endpoint_config: Endpoint configuration with MCP URL and scopes.
        storage: Token storage adapter backed by ``tokens.json``.
        redirect_uri: OAuth redirect URI registered via RFC 7591 DCR.

    Returns:
        Configured ``OAuthClientProvider`` that raises ``AuthRequiredError`` if login is needed.
    """
    client_metadata = _build_client_metadata(endpoint_config, redirect_uri)

    async def _redirect_handler(authorization_url: str) -> None:
        _ = authorization_url
        msg = f"Authentication required for {platform.value}. Run 'bhookh auth login {platform.value}'."
        raise AuthRequiredError(msg)

    async def _callback_handler() -> tuple[str, str | None]:
        msg = f"Authentication required for {platform.value}. Run 'bhookh auth login {platform.value}'."
        raise AuthRequiredError(msg)

    return OAuthClientProvider(
        server_url=str(endpoint_config.mcp_url),
        client_metadata=client_metadata,
        storage=storage,
        redirect_handler=_redirect_handler,
        callback_handler=_callback_handler,
        timeout=_OAUTH_TIMEOUT_SECONDS,
    )
