"""Command line entry point."""

from __future__ import annotations

from importlib.metadata import version
from typing import Annotated

import typer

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
        launch_ui()
    except Exception as error:
        from setup_system.sdk.diagnostics import Redactor, present_error

        typer.echo(present_error(error, Redactor()).text, err=True)
        raise typer.Exit(1) from None


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
