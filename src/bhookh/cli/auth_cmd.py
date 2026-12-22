"""Typer subcommands for ``bhookh auth`` (login, status, refresh, logout)."""

from __future__ import annotations

import asyncio
import json
from enum import StrEnum
from typing import Annotated

import typer
from rich.console import Console

from bhookh.auth.models import AuthStatus, Platform
from bhookh.auth.service import AuthService
from bhookh.cli.render import render_auth_reports, render_oauth_link, render_saved_addresses
from bhookh.config import get_settings

auth_app = typer.Typer(
    name="auth",
    help="Authenticate and manage Swiggy Food and Zomato MCP OAuth 2.1 sessions.",
    no_args_is_help=True,
)


class PlatformTarget(StrEnum):
    """CLI target selector for authentication subcommands."""

    SWIGGY = "swiggy"
    ZOMATO = "zomato"
    ALL = "all"


def _resolve_platforms(target: PlatformTarget) -> list[Platform]:
    """Expand a CLI platform target into an ordered list of platforms.

    Args:
        target: Requested platform selector (``swiggy``, ``zomato``, or ``all``).

    Returns:
        Ordered list of ``Platform`` enum values.
    """
    if target is PlatformTarget.SWIGGY:
        return [Platform.SWIGGY]
    if target is PlatformTarget.ZOMATO:
        return [Platform.ZOMATO]
    return [Platform.SWIGGY, Platform.ZOMATO]


def get_auth_service() -> AuthService:
    """Create an ``AuthService`` instance for CLI handlers.

    Returns:
        Configured ``AuthService`` instance.
    """
    return AuthService(settings=get_settings())


@auth_app.command("login")
def login_command(
    platform: Annotated[
        PlatformTarget,
        typer.Argument(help="Platform to authenticate: swiggy, zomato, or all."),
    ] = PlatformTarget.ALL,
    no_browser: Annotated[
        bool,
        typer.Option(
            "--no-browser",
            help="Print the clickable authorization URL without auto-opening a browser.",
        ),
    ] = False,
    redirect_uri: Annotated[
        str | None,
        typer.Option(
            "--redirect-uri",
            help="Override the OAuth callback redirect URI (e.g., Zomato whitelisted URI).",
        ),
    ] = None,
    manual: Annotated[
        bool,
        typer.Option(
            "--manual",
            help="Skip local loopback server and prompt to paste the final redirect URL.",
        ),
    ] = False,
    port: Annotated[
        int | None,
        typer.Option(
            "--port",
            min=1,
            max=65535,
            help="Fixed local loopback TCP port (default: ephemeral free port).",
        ),
    ] = None,
    skip_verify: Annotated[
        bool,
        typer.Option(
            "--skip-verify",
            help="Store tokens without running the post-login read-only address verification.",
        ),
    ] = False,
) -> None:
    """Authenticate Swiggy Food and/or Zomato via OAuth 2.1 + PKCE in your browser.

    Args:
        platform: Target platform(s) to authenticate.
        no_browser: Whether to suppress auto-opening the browser.
        redirect_uri: Optional custom OAuth redirect URI.
        manual: Whether to use manual redirect URL paste instead of loopback server.
        port: Optional fixed loopback port.
        skip_verify: Whether to skip post-login MCP address verification.

    Raises:
        typer.Exit: With code 1 if any requested platform fails authentication.
    """
    console = Console()
    service = get_auth_service()
    targets = _resolve_platforms(platform)

    async def _run() -> list:
        results = []
        for target in targets:
            report = await service.login(
                target,
                open_browser=not no_browser,
                redirect_uri=redirect_uri,
                manual=manual,
                port=port,
                skip_verify=skip_verify,
                on_auth_url=lambda url, p=target: render_oauth_link(p, url, console=console),
            )
            results.append(report)
        return results

    reports = asyncio.run(_run())
    render_auth_reports(reports, console=console, title="bhookh Authentication Verification")

    if any(r.status is not AuthStatus.CONNECTED for r in reports):
        raise typer.Exit(code=1)


@auth_app.command("status")
def status_command(
    offline: Annotated[
        bool,
        typer.Option(
            "--offline",
            help="Inspect local tokens.json presence/expiry without network calls.",
        ),
    ] = False,
    as_json: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Emit machine-readable JSON array of platform auth reports.",
        ),
    ] = False,
) -> None:
    """Check authentication status for Swiggy Food and Zomato.

    Args:
        offline: If ``True``, skip live MCP verification and check local tokens only.
        as_json: If ``True``, print JSON array instead of a Rich table.

    Raises:
        typer.Exit: With code 1 if either platform is not connected.
    """
    console = Console()
    service = get_auth_service()
    reports = asyncio.run(
        service.status(platforms=[Platform.SWIGGY, Platform.ZOMATO], offline=offline)
    )

    if as_json:
        payload = [r.model_dump(mode="json") for r in reports]
        typer.echo(json.dumps(payload, indent=2))
    else:
        render_auth_reports(
            reports,
            console=console,
            title="bhookh Platform Authentication Status",
        )

    if any(r.status is not AuthStatus.CONNECTED for r in reports):
        raise typer.Exit(code=1)


@auth_app.command("refresh")
def refresh_command(
    platform: Annotated[
        PlatformTarget,
        typer.Argument(help="Platform to refresh: swiggy, zomato, or all."),
    ] = PlatformTarget.ALL,
) -> None:
    """Force an OAuth refresh-token exchange without opening a browser.

    Args:
        platform: Target platform(s) to refresh.

    Raises:
        typer.Exit: With code 1 if any requested platform fails to refresh.
    """
    console = Console()
    service = get_auth_service()
    targets = _resolve_platforms(platform)

    async def _run() -> list:
        return [await service.refresh(target) for target in targets]

    reports = asyncio.run(_run())
    render_auth_reports(reports, console=console, title="bhookh Token Refresh")

    if any(r.status is not AuthStatus.CONNECTED for r in reports):
        raise typer.Exit(code=1)


@auth_app.command("logout")
def logout_command(
    platform: Annotated[
        PlatformTarget,
        typer.Argument(help="Platform to log out: swiggy, zomato, or all."),
    ] = PlatformTarget.ALL,
) -> None:
    """Clear stored OAuth tokens and client metadata for one or both platforms.

    Args:
        platform: Target platform(s) to disconnect.
    """
    console = Console()
    service = get_auth_service()
    targets = _resolve_platforms(platform)

    async def _run() -> list:
        return [await service.logout(target) for target in targets]

    reports = asyncio.run(_run())
    render_auth_reports(reports, console=console, title="bhookh Logout")


def addresses_command(
    platform: Annotated[
        PlatformTarget,
        typer.Argument(help="Platform to list saved addresses for: swiggy, zomato, or all."),
    ] = PlatformTarget.ALL,
    as_json: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Emit structured JSON mapping each platform to its saved delivery addresses.",
        ),
    ] = False,
) -> None:
    """List saved delivery addresses across Swiggy Food and Zomato (read-only).

    Args:
        platform: Target platform(s) to fetch saved addresses from.
        as_json: If ``True``, emit structured JSON instead of a Rich table.

    Raises:
        typer.Exit: With code 1 if no requested platform returned saved addresses.
    """
    console = Console()
    service = get_auth_service()
    targets = _resolve_platforms(platform)
    reports = asyncio.run(service.status(platforms=targets, offline=False))

    if as_json:
        payload = {
            report.platform.value: [loc.model_dump(mode="json") for loc in report.addresses]
            for report in reports
        }
        typer.echo(json.dumps(payload, indent=2))
    else:
        render_saved_addresses(reports, console=console)

    if not any(r.status is AuthStatus.CONNECTED and r.addresses for r in reports):
        raise typer.Exit(code=1)
