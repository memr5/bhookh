"""Factory for ``mcp.client.auth.OAuthClientProvider`` with clickable terminal UX."""

from __future__ import annotations

import asyncio
import webbrowser
from collections.abc import Awaitable, Callable

from mcp.client.auth import OAuthClientProvider
from mcp.shared.auth import OAuthClientMetadata
from pydantic import AnyUrl
from rich.console import Console

from bhookh.auth.models import Platform, PlatformEndpointConfig
from bhookh.auth.storage import FileTokenStorage
from bhookh.cli.render import render_oauth_link

AuthUrlCallback = Callable[[str], None]
CallbackHandler = Callable[[], Awaitable[tuple[str, str | None]]]


class AuthRequiredError(RuntimeError):
    """Raised when an interactive OAuth login is required during a non-interactive call."""


def build_oauth_provider(
    platform: Platform,
    endpoint_config: PlatformEndpointConfig,
    storage: FileTokenStorage,
    redirect_uri: str,
    *,
    open_browser: bool = True,
    callback_handler: CallbackHandler | None = None,
    on_auth_url: AuthUrlCallback | None = None,
    console: Console | None = None,
    interactive: bool = True,
    timeout: float = 300.0,
) -> OAuthClientProvider:
    """Create a configured ``OAuthClientProvider`` for a food delivery MCP server.

    Args:
        platform: Target platform (Swiggy Food or Zomato).
        endpoint_config: Endpoint configuration with MCP URL and scopes.
        storage: Token storage adapter backed by ``tokens.json``.
        redirect_uri: OAuth redirect URI registered via RFC 7591 DCR.
        open_browser: Whether to call ``webbrowser.open`` in addition to printing the link.
        callback_handler: Async callable returning ``(authorization_code, state)``.
        on_auth_url: Optional custom hook invoked with the authorization URL instead of Rich output.
        console: Optional Rich ``Console`` used when printing the clickable authorization link.
        interactive: If ``False``, raises ``AuthRequiredError`` instead of initiating browser login.
        timeout: Timeout in seconds for OAuth network operations.

    Returns:
        Configured ``OAuthClientProvider`` ready to attach as ``httpx.AsyncClient(auth=...)``.
    """
    scope_str = " ".join(endpoint_config.default_scopes) if endpoint_config.default_scopes else None
    client_metadata = OAuthClientMetadata(
        client_name="bhookh",
        redirect_uris=[AnyUrl(redirect_uri)],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        scope=scope_str,
    )

    async def _redirect_handler(authorization_url: str) -> None:
        if not interactive:
            msg = f"Authentication required for {platform.value}. Run 'bhookh auth login {platform.value}'."
            raise AuthRequiredError(msg)
        if on_auth_url is not None:
            on_auth_url(authorization_url)
        else:
            render_oauth_link(platform, authorization_url, console=console)
        if open_browser:
            await asyncio.to_thread(webbrowser.open, authorization_url)

    async def _non_interactive_callback() -> tuple[str, str | None]:
        msg = f"Authentication required for {platform.value}. Run 'bhookh auth login {platform.value}'."
        raise AuthRequiredError(msg)

    return OAuthClientProvider(
        server_url=str(endpoint_config.mcp_url),
        client_metadata=client_metadata,
        storage=storage,
        redirect_handler=_redirect_handler,
        callback_handler=callback_handler if interactive else _non_interactive_callback,
        timeout=timeout,
    )
