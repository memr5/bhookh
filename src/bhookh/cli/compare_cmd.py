"""Typer commands for ``bhookh compare`` and ``bhookh chat``."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated

import langsmith as ls
import typer
from pydantic import ValidationError
from rich.console import Console
from rich.text import Text

from bhookh.agent.graph import run_comparison
from bhookh.auth.models import Platform
from bhookh.auth.service import AuthService
from bhookh.cli.render import (
    render_auth_reports,
    render_comparison_result,
    render_saved_addresses,
)
from bhookh.config import BhookhSettings, get_settings
from bhookh.models.comparison import ComparisonResult
from bhookh.observability.tracing import ComparisonEntrypoint, flush_tracing


async def _execute_comparison(
    query: str,
    *,
    swiggy_address_id: str | None,
    zomato_address_id: str | None,
    address: str | None,
    model: str | None,
    settings: BhookhSettings,
    entrypoint: ComparisonEntrypoint,
    thread_id: str | None,
) -> ComparisonResult:
    """Invoke the LangGraph comparator workflow for a single query.

    Args:
        query: Natural-language food query.
        swiggy_address_id: Optional explicit Swiggy Food saved address selector (badge or ID).
        zomato_address_id: Optional explicit Zomato saved address selector (badge or ID).
        address: Optional cross-platform free-text address hint override.
        model: Optional LLM model override.
        settings: Resolved runtime settings from the CLI composition root.
        entrypoint: Origin entrypoint (``"cli"`` or ``"chat"``).
        thread_id: Optional session/thread correlation ID (``None`` for single-shot ``compare``).

    Returns:
        Structured ``ComparisonResult``.
    """
    model_name = model or settings.model
    return await run_comparison(
        query,
        swiggy_address_id=swiggy_address_id,
        zomato_address_id=zomato_address_id,
        address_hint_override=address,
        model_name=model_name,
        settings=settings,
        entrypoint=entrypoint,
        thread_id=thread_id,
    )


def _format_chat_prompt(
    swiggy_address: str | None,
    zomato_address: str | None,
    address_hint: str | None,
) -> str:
    """Build the interactive chat prompt reflecting active address selectors.

    Args:
        swiggy_address: Active explicit Swiggy Food address selector, if set.
        zomato_address: Active explicit Zomato address selector, if set.
        address_hint: Active shared free-text address hint, if set.

    Returns:
        Concise prompt prefix string such as ``bhookh[sw:shantiniketan-4k]> ``.
    """
    parts: list[str] = []
    if swiggy_address:
        parts.append(f"sw:{swiggy_address}")
    if zomato_address:
        parts.append(f"zm:{zomato_address}")
    if parts:
        return f"bhookh[{','.join(parts)}]> "
    if address_hint:
        return f"bhookh[hint:{address_hint}]> "
    return "bhookh> "


def compare_command(
    query: Annotated[
        str,
        typer.Argument(
            help="Natural-language food query (e.g. 'Chicken Biryani from Meghana Foods').",
        ),
    ],
    swiggy_address: Annotated[
        str | None,
        typer.Option(
            "--swiggy-address",
            help="Explicit Swiggy Food saved address selector (badge or native address ID).",
        ),
    ] = None,
    zomato_address: Annotated[
        str | None,
        typer.Option(
            "--zomato-address",
            help="Explicit Zomato saved address selector (badge or native address ID).",
        ),
    ] = None,
    address: Annotated[
        str | None,
        typer.Option(
            "--address",
            help=(
                "Explicit cross-platform free-text address hint: label (e.g. 'Work', 'Home'), "
                "building/society name, street substring, badge, or address ID."
            ),
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            help="Override LLM model string (defaults to MODEL / Google Gemini).",
        ),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Emit structured ComparisonResult JSON instead of Rich tables.",
        ),
    ] = False,
) -> None:
    """Compare true landed food delivery prices across Swiggy Food and Zomato.

    Args:
        query: Natural-language food comparison query.
        swiggy_address: Optional explicit Swiggy Food address selector (badge or ID).
        zomato_address: Optional explicit Zomato address selector (badge or ID).
        address: Optional cross-platform free-text address hint.
        model: Optional LLM model override.
        as_json: If ``True``, print machine-readable JSON.

    Raises:
        typer.Exit: With code 1 on fatal configuration or zero-authenticated-platforms errors.
    """
    console = Console()
    err_console = Console(stderr=True)
    try:
        settings = get_settings()
    except ValidationError as exc:
        err_console.print(f"[bold red]Configuration error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    try:
        result = asyncio.run(
            _execute_comparison(
                query,
                swiggy_address_id=swiggy_address,
                zomato_address_id=zomato_address,
                address=address,
                model=model,
                settings=settings,
                entrypoint="cli",
                thread_id=None,
            )
        )
    # Top-level CLI boundary: surface unexpected workflow/LLM errors cleanly without a raw traceback.
    except Exception as exc:
        err_console.print(f"[bold red]Comparison failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc
    finally:
        flush_tracing(timeout=5.0)

    if as_json:
        typer.echo(json.dumps(result.model_dump(mode="json"), indent=2))
    else:
        render_comparison_result(result, console=console)


def chat_command(
    swiggy_address: Annotated[
        str | None,
        typer.Option(
            "--swiggy-address",
            help="Initial explicit Swiggy Food saved address selector (badge or native ID).",
        ),
    ] = None,
    zomato_address: Annotated[
        str | None,
        typer.Option(
            "--zomato-address",
            help="Initial explicit Zomato saved address selector (badge or native ID).",
        ),
    ] = None,
    address: Annotated[
        str | None,
        typer.Option(
            "--address",
            help=(
                "Initial cross-platform free-text address hint (label, building/society, "
                "badge, or ID) for the chat session."
            ),
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            help="Override LLM model string (defaults to MODEL / Google Gemini).",
        ),
    ] = None,
) -> None:
    """Start an interactive multi-turn food price comparison REPL.

    Supports built-in commands: ``/auth``, ``/address``, ``/address swiggy <badge|id>``,
    ``/address zomato <badge|id>``, ``/address clear``, ``/address <hint>``, and ``/exit``.

    Args:
        swiggy_address: Initial explicit Swiggy Food saved address selector.
        zomato_address: Initial explicit Zomato saved address selector.
        address: Initial shared free-text address hint.
        model: Optional LLM model override.

    Raises:
        typer.Exit: With code 1 on fatal configuration validation errors.
    """
    console = Console()
    err_console = Console(stderr=True)
    try:
        settings = get_settings()
    except ValidationError as exc:
        err_console.print(f"[bold red]Configuration error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    session_thread_id = str(ls.uuid7())
    current_swiggy = swiggy_address.strip() if swiggy_address and swiggy_address.strip() else None
    current_zomato = zomato_address.strip() if zomato_address and zomato_address.strip() else None
    current_hint = address.strip() if address and address.strip() else None
    pending_context: str | None = None

    console.print(
        "[bold cyan]bhookh chat[/bold cyan] — Type a food query to compare Swiggy vs Zomato.\n"
        "Commands: [bold]/auth[/bold], [bold]/address[/bold] (list), "
        "[bold]/address swiggy <badge|id>[/bold], [bold]/address zomato <badge|id>[/bold], "
        "[bold]/address <hint>[/bold], [bold]/address clear[/bold], [bold]/exit[/bold]"
    )

    try:
        while True:
            prompt_prefix = _format_chat_prompt(current_swiggy, current_zomato, current_hint)
            try:
                raw = console.input(Text(prompt_prefix, style="bold green")).strip()
            except (EOFError, KeyboardInterrupt):
                console.print("\nGoodbye!")
                break

            if not raw:
                continue
            if raw.lower() in {"/exit", "/quit", "exit", "quit"}:
                console.print("Goodbye!")
                break
            if raw.lower() == "/auth":
                reports = asyncio.run(
                    AuthService(settings=settings).status(
                        platforms=[Platform.SWIGGY, Platform.ZOMATO],
                        offline=False,
                    )
                )
                render_auth_reports(
                    reports,
                    console=console,
                    title="bhookh Platform Authentication Status",
                )
                continue
            if raw.lower() == "/address" or raw.lower().startswith("/address "):
                parts = raw.split(maxsplit=2)
                if len(parts) < 2:
                    console.print(
                        f"Active address selectors — Swiggy: [bold]{current_swiggy or 'default'}[/bold] | "
                        f"Zomato: [bold]{current_zomato or 'default'}[/bold] | "
                        f"Shared hint: [bold]{current_hint or 'none'}[/bold]"
                    )
                    try:
                        reports = asyncio.run(
                            AuthService(settings=settings).status(
                                platforms=[Platform.SWIGGY, Platform.ZOMATO],
                                offline=False,
                            )
                        )
                        render_saved_addresses(reports, console=console)
                    # Keep the interactive REPL alive if address fetching fails unexpectedly.
                    except Exception as exc:
                        console.print(f"[bold red]Could not list saved addresses:[/bold red] {exc}")
                elif parts[1].lower() == "clear" and len(parts) == 2:
                    current_swiggy = None
                    current_zomato = None
                    current_hint = None
                    pending_context = None
                    console.print("Cleared all address overrides (using platform defaults).")
                elif parts[1].lower() in {"swiggy", "zomato"}:
                    platform_key = parts[1].lower()
                    if len(parts) < 3 or not parts[2].strip():
                        console.print(
                            f"[yellow]Usage:[/yellow] /address {platform_key} <badge-or-id>"
                        )
                    else:
                        selector = parts[2].strip()
                        if platform_key == "swiggy":
                            current_swiggy = selector
                        else:
                            current_zomato = selector
                        current_hint = None
                        pending_context = None
                        console.print(
                            f"{platform_key.title()} delivery address set to: [bold]{selector}[/bold]"
                        )
                else:
                    hint_value = raw.split(maxsplit=1)[1].strip()
                    current_swiggy = None
                    current_zomato = None
                    current_hint = hint_value
                    pending_context = None
                    console.print(
                        f"Shared delivery address hint set to: [bold]{current_hint}[/bold]"
                    )
                continue

            effective_query = f"{pending_context} {raw}".strip() if pending_context else raw
            try:
                result = asyncio.run(
                    _execute_comparison(
                        effective_query,
                        swiggy_address_id=current_swiggy,
                        zomato_address_id=current_zomato,
                        address=current_hint,
                        model=model,
                        settings=settings,
                        entrypoint="chat",
                        thread_id=session_thread_id,
                    )
                )
                render_comparison_result(result, console=console)
                pending_context = effective_query if result.clarification_needed else None
            # Keep the interactive REPL alive on unexpected per-turn comparison failures.
            except Exception as exc:
                console.print(f"[bold red]Error:[/bold red] {exc}")
                pending_context = None
    finally:
        flush_tracing(timeout=5.0)
