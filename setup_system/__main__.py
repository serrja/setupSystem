"""Command line entry point."""

from __future__ import annotations

import sys
from importlib.metadata import version
from typing import Annotated

import typer
from rich.console import Console

cli = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


@cli.command()
def launch(
    show_version: Annotated[
        bool, typer.Option("--version", is_eager=True, help="Show the installed version and exit.")
    ] = False,
) -> None:
    """Open the workstation configuration interface."""
    if show_version:
        typer.echo(version("setup-system"))
        return

    from setup_system.bootstrap import launch_ui

    try:
        if not sys.stdin.isatty() or not sys.stdout.isatty() or Console().is_dumb_terminal:
            from setup_system.errors.catalog import ERROR_UI_TERMINAL_REQUIRED
            from setup_system.sdk.errors import SetupError

            raise SetupError(ERROR_UI_TERMINAL_REQUIRED)
        launch_ui()
    except Exception as error:
        from setup_system.diagnostics import Redactor, present_error
        from setup_system.errors import exit_status

        typer.echo(present_error(error, Redactor()).text, err=True)
        raise typer.Exit(exit_status(error)) from None


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
