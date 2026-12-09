"""Command line entry point."""

from __future__ import annotations

import sys
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from setup_system.enums.exit_code import ExitCode

cli = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


@cli.command()
def launch(
    show_version: Annotated[
        bool, typer.Option("--version", is_eager=True, help="Show the installed version and exit.")
    ] = False,
    env_file: Annotated[
        Path | None, typer.Option("--env-file", help="Select the dotenv configuration document.")
    ] = None,
) -> None:
    """Open the workstation configuration interface."""
    if show_version:
        typer.echo(version("setup-system"))
        return

    from rich.console import Console

    from setup_system.bootstrap import launch_ui
    from setup_system.errors.catalog import ERROR_UI_TERMINAL_REQUIRED
    from setup_system.sdk.errors import SetupError

    if not sys.stdin.isatty() or not sys.stdout.isatty() or Console().is_dumb_terminal:
        raise SetupError(ERROR_UI_TERMINAL_REQUIRED)
    launch_ui(env_file=env_file)


def main() -> None:
    try:
        # Typer handles parser errors, EOF/Abort and KeyboardInterrupt during invocation.
        cli()
    except KeyboardInterrupt:
        raise SystemExit(ExitCode.INTERRUPTED) from None
    except Exception as error:
        from setup_system.diagnostics import Redactor, present_error

        typer.echo(present_error(error, Redactor()).text, err=True)
        raise SystemExit(ExitCode.FAILURE) from None


if __name__ == "__main__":
    main()
