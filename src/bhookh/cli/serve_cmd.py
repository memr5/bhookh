"""Typer command for launching the local price comparison PWA server."""

from __future__ import annotations

from typing import Annotated

import typer
import uvicorn
from pydantic import ValidationError
from rich.console import Console

from bhookh.config import get_settings
from bhookh.web.app import create_web_app


def serve_command(
    host: Annotated[
        str,
        typer.Option(
            "--host",
            help="Bind host for the web server (defaults to local-only 127.0.0.1).",
        ),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option(
            "--port",
            min=1,
            max=65535,
            help="TCP port for the web server.",
        ),
    ] = 8000,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            help="Override LLM model string (defaults to MODEL / Google Gemini).",
        ),
    ] = None,
) -> None:
    """Launch the mobile-first bhookh price comparison web app (PWA).

    Args:
        host: Host interface to bind (default ``127.0.0.1``).
        port: TCP port to listen on (default ``8000``).
        model: Optional LLM model override forwarded to the comparison workflow.

    Raises:
        typer.Exit: With code 1 if configuration validation fails.
    """
    try:
        settings = get_settings()
    except ValidationError as exc:
        err_console = Console(stderr=True)
        err_console.print(f"[bold red]Configuration error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc
    model_name = model or settings.model
    web_app = create_web_app(settings=settings, model_name=model_name)
    uvicorn.run(web_app, host=host, port=port)
