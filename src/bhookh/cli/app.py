"""Root Typer CLI application for ``bhookh``."""

from __future__ import annotations

import typer

from bhookh.cli.auth_cmd import addresses_command, auth_app
from bhookh.cli.compare_cmd import chat_command, compare_command
from bhookh.config import load_env

app = typer.Typer(
    name="bhookh",
    help="Cross-platform food delivery price comparator for Swiggy Food and Zomato.",
    no_args_is_help=True,
)


@app.callback()
def _startup() -> None:
    """Load ``.env`` configuration before executing any CLI command."""
    load_env()


app.add_typer(auth_app, name="auth")
app.command("addresses")(addresses_command)
app.command("compare")(compare_command)
app.command("chat")(chat_command)
