"""Import historical storage locations while preserving the original bytes."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
from uuid import uuid4

import anyio
import tomlkit
from platformdirs import user_config_path, user_state_path
from pydantic import SecretStr
from setup_system_sdk.adapters.posix.atomic_rename import rename_new
from setup_system_sdk.operations.files.file_publication import move_new
from setup_system_sdk.operations.files.user_storage import private_directory, publish_revision
from sqlalchemy.ext.asyncio import AsyncEngine

from setup_system.configuration.profiles import SettingsStore, _directory, _Document, _read
from setup_system.configuration.settings import Settings
from setup_system.infrastructure.database.engine import create_engine
from setup_system.infrastructure.database.migrations import (
    backup,
    migrate,
    runtime_schema,
    schema_lock,
    source_fingerprint,
)
from setup_system.upgrade.generations import archive_workers, finish_cutover


def import_profiles(home: Path, config: Path) -> list[Path]:
    retained: list[Path] = []
    legacy = config / "setup-system" / "plugins"
    with _directory(home, legacy, False) as root:
        if root is None:
            return retained
        plugins = sorted(os.listdir(root))
    for plugin in plugins:
        directory = legacy / plugin
        if not directory.is_dir():
            continue
        with _directory(home, directory, False) as origin:
            assert origin is not None
            fcntl.flock(origin, fcntl.LOCK_EX)
            for filename in sorted(os.listdir(origin)):
                if not filename.endswith(".toml"):
                    continue
                profile = filename.removesuffix(".toml")
                store = SettingsStore(home, config, profile=profile)
                # Current runtime path policy validates the plugin identifier.
                target = store.current_name(plugin)
                source = _read(origin, filename)
                assert source is not None
                _Document.model_validate(tomlkit.parse(source.data.decode()).unwrap())
                with _directory(home, store.directory, True) as dest:
                    assert dest is not None
                    fcntl.flock(dest, fcntl.LOCK_EX)
                    existing = _read(dest, target)
                    if existing and existing.data != source.data:
                        raise ValueError(
                            f"Conflicting settings at {directory / filename} "
                            f"and {store.directory / target}"
                        )
                    if existing is None:
                        publish_revision(origin, filename, source, dest, target, source.data, None)
                    copied = _read(dest, target)
                    if (
                        copied is None
                        or copied.data != source.data
                        or not source.matches(origin, filename)
                    ):
                        raise ValueError("Profile changed during migration")
                    saved = f"{filename}.pre-upgrade-{uuid4().hex}"
                    rename_new(origin, filename, origin, saved)
                    os.fsync(origin)
                    if not source.matches(origin, saved):
                        raise ValueError(f"Concurrent edit preserved at {directory / saved}")
                    retained.append(directory / saved)
    return retained


async def upgrade_store(settings: Settings) -> list[Path]:
    engine = create_engine(settings)
    path = Path(engine.url.database or "")
    base = user_state_path("setup-system")
    old = base / "resources.sqlite3"
    explicit = "SETUP_SYSTEM_DATABASE_URL" in os.environ
    try:
        worker_backup = await anyio.to_thread.run_sync(archive_workers)
        if not explicit and path == base / "v10" / "state.sqlite3" and os.path.lexists(old):
            if os.path.lexists(path):
                async with runtime_schema(engine):
                    saved = []
            else:
                saved = await _relocate(old, engine, settings)
        else:
            db_backup = await migrate(engine)
            saved = [db_backup] if db_backup else []
        saved += await anyio.to_thread.run_sync(import_profiles, Path.home(), user_config_path())
        if worker_backup:
            await anyio.to_thread.run_sync(finish_cutover, worker_backup)
            saved.append(worker_backup)
        return saved
    finally:
        await engine.dispose()


async def _relocate(source: Path, destination: AsyncEngine, settings: Settings) -> list[Path]:

    path = Path(destination.url.database or "")
    with schema_lock(source, exclusive=True), schema_lock(path, exclusive=True):
        if os.path.lexists(path):
            raise ValueError("The destination ledger appeared during migration")
        from setup_system_sdk.operations.files.user_storage import safe_file

        safe_file(source, os.getuid())
        saved = await anyio.to_thread.run_sync(backup, source)
        # Keep the source and a verified SQLite backup while the detached copy is upgraded.
        candidate = await anyio.to_thread.run_sync(backup, source)
        source_sha256 = await anyio.to_thread.run_sync(source_fingerprint, source)
        copied = create_engine(
            settings.model_copy(
                update={
                    "database_url": SecretStr(str(destination.url.set(database=str(candidate))))
                }
            )
        )
        try:
            await migrate(copied)
            if await anyio.to_thread.run_sync(source_fingerprint, source) != source_sha256:
                raise ValueError("Retained ledger changed during migration")
            async with copied.begin() as connection:
                await connection.exec_driver_sql(
                    "INSERT INTO imported_ledgers VALUES (?, ?, ?)",
                    (str(source), str(saved), source_sha256),
                )

        finally:
            await copied.dispose()
        with private_directory(path.parent):
            move_new(candidate, path)
        return [saved]
