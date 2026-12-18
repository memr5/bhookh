"""Typer commands for ``bhookh compare`` and ``bhookh chat``."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated

import typer
from rich.console import Console

from bhookh.agent.graph import run_comparison
from bhookh.auth.service import AuthService
from bhookh.cli.render import (
    render_auth_reports,
    render_comparison_result,
    render_saved_addresses,
)
from bhookh.models.comparison import ComparisonResult


async def _execute_comparison(
    query: str,
    *,
    address: str | None = None,
    model: str | None = None,
) -> ComparisonResult:
    """Invoke the LangGraph comparator workflow for a single query.

    Args:
        query: Natural-language food query.
        address: Optional saved address label override.
        model: Optional LLM model override.

    Returns:
        Structured ``ComparisonResult``.
    """
    return await run_comparison(query, address_override=address, model_name=model)


def compare_command(
    query: Annotated[
        str,
        typer.Argument(
            help="Natural-language food query (e.g. 'Chicken Biryani from Meghana Foods').",
        ),
    ],
    address: Annotated[
        str | None,
        typer.Option(
            "--address",
            help=(
                "Explicit saved delivery address selector: label (e.g. 'Work', 'Home'), "
                "building/society name, street substring, or address ID."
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
        address: Optional saved address label override.
        model: Optional LLM model override.
        as_json: If ``True``, print machine-readable JSON.

    Raises:
        typer.Exit: With code 1 on fatal configuration or zero-authenticated-platforms errors.
    """
    console = Console()
    try:
        result = asyncio.run(_execute_comparison(query, address=address, model=model))
    # Top-level CLI boundary: surface unexpected workflow/LLM errors cleanly without a raw traceback.
    except Exception as exc:
        console.print(f"[bold red]Comparison failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    if as_json:
        typer.echo(json.dumps(result.model_dump(mode="json"), indent=2))
    else:
        render_comparison_result(result, console=console)


def chat_command(
    address: Annotated[
        str | None,
        typer.Option(
            "--address",
            help=(
                "Initial saved delivery address selector (label, building/society name, or ID) "
                "for the chat session."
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

    Supports built-in commands: ``/auth``, ``/address``, ``/address <label-or-building>``,
    and ``/exit``.

    Args:
        address: Initial saved delivery address selector.
        model: Optional LLM model override.
    """
    console = Console()
    current_address = address
    pending_context: str | None = None

    console.print(
        "[bold cyan]bhookh chat[/bold cyan] — Type a food query to compare Swiggy vs Zomato.\n"
        "Commands: [bold]/auth[/bold], [bold]/address[/bold] (list), "
        "[bold]/address <label-or-building>[/bold], [bold]/exit[/bold]"
    )

    while True:
        prompt_prefix = f"bhookh[{current_address}]> " if current_address else "bhookh> "
        try:
            raw = console.input(f"[bold green]{prompt_prefix}[/bold green]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye!")
            break

        if not raw:
            continue
        if raw.lower() in {"/exit", "/quit", "exit", "quit"}:
            console.print("Goodbye!")
            break
        if raw.lower() == "/auth":
            reports = asyncio.run(AuthService().status(offline=False))
            render_auth_reports(reports, console=console)
            continue
        if raw.lower().startswith("/address"):
            parts = raw.split(maxsplit=1)
            if len(parts) < 2 or not parts[1].strip():
                console.print(
                    f"Current address override: {current_address or '(platform default)'}"
                )
                try:
                    reports = asyncio.run(AuthService().status(offline=False))
                    render_saved_addresses(reports, console=console)
                # Keep the interactive REPL alive if address fetching fails unexpectedly.
                except Exception as exc:
                    console.print(f"[bold red]Could not list saved addresses:[/bold red] {exc}")
            else:
                current_address = parts[1].strip()
                console.print(f"Delivery address switched to: [bold]{current_address}[/bold]")
            continue

        effective_query = f"{pending_context} {raw}".strip() if pending_context else raw
        try:
            result = asyncio.run(
                _execute_comparison(
                    effective_query,
                    address=current_address,
                    model=model,
                )
            )
            render_comparison_result(result, console=console)
            pending_context = effective_query if result.clarification_needed else None
        # Keep the interactive REPL alive on unexpected per-turn comparison failures.
        except Exception as exc:
            console.print(f"[bold red]Error:[/bold red] {exc}")
            pending_context = None
