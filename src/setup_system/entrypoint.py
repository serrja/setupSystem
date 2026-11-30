"""Open the Textual interface or migrate the local database."""

import os
from importlib.metadata import version
from pathlib import Path
from typing import Annotated
from uuid import UUID

import anyio
import typer
from platformdirs import user_state_path
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import FailureReport, OperationError

from setup_system.errors import normalize_failure, with_journal_error
from setup_system.journal import Journal
from setup_system.ui.error_presenter import show_cli
from setup_system.upgrade.retained import RepairAction

cli = typer.Typer(
    add_completion=False,
    pretty_exceptions_enable=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _user() -> None:
    if os.getuid() == 0 or os.geteuid() != os.getuid():
        raise typer.BadParameter("Run setup-system as the database owner")


async def _open() -> None:
    from setup_system.app import SetupApp
    from setup_system.bootstrap import runtime

    if not os.isatty(0) or not os.isatty(1):
        raise OperationError(
            FailureReport(
                code=ErrorCode.CONFIGURATION_INVALID,
                message="An interactive terminal is required.",
                hint="Start setup-system in a terminal, or use --help for commands.",
            )
        )
    async with runtime() as services:
        app = SetupApp(services)
        await app.run_async()
        if app.fatal_report:
            show_cli(app.fatal_report)
        if app.return_code:
            raise typer.Exit(app.return_code)


@cli.callback(invoke_without_command=True)
def open_app(
    ctx: typer.Context,
    show_version: Annotated[
        bool, typer.Option("--version", is_eager=True, help="Print the installed version.")
    ] = False,
) -> None:
    """Inspect and configure activated plugins."""
    if show_version:
        typer.echo(version("setup-system"))
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        _user()
        anyio.run(_open, backend="asyncio")


async def _migrate() -> None:
    from setup_system.configuration.settings import Settings
    from setup_system.infrastructure.database.migrations import HEAD
    from setup_system.infrastructure.plugins.storage_epoch import BACKUP
    from setup_system.upgrade.state import upgrade_store

    for retained in await upgrade_store(Settings()):
        typer.echo(f"Backup saved to {retained}")
        if retained.name == BACKUP:
            typer.echo("Review and confirm a current release descriptor for each desired plugin.")
    typer.echo(f"Database revision {HEAD}")


@cli.command("migrate")
def migrate_command() -> None:
    """Upgrade the selected database under its exclusive schema lease."""
    _user()
    anyio.run(_migrate, backend="asyncio")


@cli.command("migrate-settings")
def migrate_settings_command(
    plugin: str,
    descriptor: Annotated[
        str | None, typer.Option(help="Activate this reviewed release and upgrade its profile.")
    ] = None,
    sha256: Annotated[
        str | None, typer.Option(help="Approved SHA-256 of the descriptor bytes.")
    ] = None,
) -> None:
    """Upgrade a profile using its selected worker's declared converter and preserve a backup."""
    from setup_system.bootstrap import runtime

    _user()
    if bool(descriptor) != bool(sha256):
        raise typer.BadParameter("Provide both --descriptor and --sha256 to activate a release")

    async def upgrade() -> None:
        async with runtime() as services:
            if descriptor is None or sha256 is None:
                result = await services.plugins.upgrade_profile(plugin)
                typer.echo(f"Verified {plugin} profile schema {result.version}")
                return
            release = await services.plugins.preview_release(descriptor)
            if release.manifest.id != plugin:
                raise ValueError(
                    f"The descriptor belongs to {release.manifest.id}, expected {plugin}"
                )
            state = await services.plugins.activate(release, sha256, upgrade_settings=True)
            typer.echo(
                f"Verified {plugin} {state.manifest.version} "
                f"and profile schema {state.manifest.settings_version}"
            )

    anyio.run(upgrade, backend="asyncio")


@cli.command("repair-retained")
def repair_retained_command(
    action: RepairAction,
    runtime: Annotated[
        Path, typer.Option(help="Absolute path to the original isolated host environment.")
    ],
    runtime_sha256: Annotated[
        str, typer.Option(help="Fingerprint of the reviewed original environment.")
    ],
    operation: Annotated[UUID | None, typer.Option(help="Original operation UUID.")] = None,
) -> None:
    """Inspect or recover a prior operation through its original host and workers."""
    from setup_system.upgrade.retained import repair

    _user()
    raise typer.Exit(repair(runtime, runtime_sha256, action, operation))


def main() -> None:
    try:
        cli()
    except Exception as failure:
        detail = normalize_failure(failure, stage="startup")
        try:
            Journal(user_state_path("setup-system") / "diagnostics").record_failure(
                detail, failure, stage="startup"
            )
        except Exception as storage_error:
            detail = with_journal_error(detail, storage_error)
        show_cli(detail)
        raise SystemExit(1) from None
