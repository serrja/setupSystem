"""Validate schema identity and migrate a private database under a process lease."""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import sqlite3
import stat
from collections.abc import AsyncIterator, Iterator
from contextlib import ExitStack, asynccontextmanager, closing, contextmanager
from functools import lru_cache
from importlib import resources
from pathlib import Path
from uuid import uuid4

import anyio
from alembic import command
from alembic.config import Config
from platformdirs import user_state_path
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import FailureReport, OperationError
from setup_system_sdk.operations.files.user_storage import private_directory, safe_file
from sqlalchemy import create_engine
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from setup_system.infrastructure.database.engine import prepare_file

BASELINE = "1200cafe0001"
STEPS = "1200cafe0002"
PREVIOUS = "1200cafe0003"
HEAD = "1400cafe0001"
V10 = "1000a10c0001"


def script_location() -> Path:
    package = resources.files("setup_system").joinpath("_migrations")
    if package.is_dir():
        return Path(str(package))
    source = Path(__file__).resolve().parents[4] / "migrations"
    if not (source / "env.py").is_file():
        raise RuntimeError("The installed migration history is missing")
    return source


def config(connection: Connection, *, v10: bool = False) -> Config:
    cfg = Config()
    cfg.set_main_option("path_separator", "os")
    location = script_location()
    cfg.set_main_option("script_location", str(location).replace("%", "%%"))
    if v10:
        cfg.set_main_option("version_locations", str(location / "v10").replace("%", "%%"))
        cfg.attributes["version_table"] = "setup_system_v10_revision"
    cfg.attributes["connection"] = connection
    return cfg


def schema(connection: Connection) -> dict[str, tuple[str, ...]]:
    # Preserve quoted literals and operators when comparing constraints and partial indexes.
    rows = connection.exec_driver_sql(
        "SELECT name, sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' ORDER BY name"
    )
    return {
        name: tuple(re.findall(r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|\w+|[^\s]", sql))
        for name, sql in rows
    }


@lru_cache(maxsize=5)
def reference(revision: str) -> dict[str, tuple[str, ...]]:
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            command.upgrade(config(connection, v10=revision == V10), revision)
            result = schema(connection)
            if revision == BASELINE:
                del result["alembic_version"]
            return result
    finally:
        engine.dispose()


def backup(path: Path) -> Path:
    destination = path.with_name(f"{path.name}.{uuid4().hex}.bak")
    with private_directory(path.parent) as parent:
        fd = os.open(
            destination.name,
            os.O_EXCL | os.O_NOFOLLOW | os.O_CREAT | os.O_WRONLY,
            0o600,
            dir_fd=parent,
        )
        try:
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
                with closing(sqlite3.connect(destination)) as copy:
                    source.backup(copy)
            os.fsync(fd)
            os.fsync(parent)
        except BaseException:
            destination.unlink()
            raise
        finally:
            os.close(fd)
    return destination


def source_fingerprint(path: Path) -> str:
    """Bind relocation to the retained SQLite main file and every durable sidecar."""
    digest = hashlib.sha256()
    for suffix in ("", "-wal", "-journal"):
        member = path.with_name(path.name + suffix)
        safe_file(member, os.getuid())
        try:
            fd = os.open(member, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            if not suffix:
                raise
            continue
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Retained ledger must be a regular file")
            digest.update(suffix.encode() + b"\0" + hashlib.file_digest(stream, "sha256").digest())
            after = member.lstat()
            if (before.st_dev, before.st_ino, before.st_ctime_ns) != (
                after.st_dev,
                after.st_ino,
                after.st_ctime_ns,
            ):
                raise ValueError("Retained ledger changed during verification")
    return digest.hexdigest()


@contextmanager
def schema_lock(path: Path, *, exclusive: bool) -> Iterator[None]:
    lock = path.with_name(path.name + ".schema.lock")
    with private_directory(path.parent) as parent:
        safe_file(lock, os.getuid())
        fd = os.open(
            lock.name, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=parent
        )
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
        ):
            raise ValueError("Unsafe database lease file")
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("The database is in use by another runtime or migration") from None
        yield
    finally:
        os.close(fd)


def current(connection: Connection) -> str | None:
    if not connection.exec_driver_sql(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='alembic_version'"
    ).first():
        return None
    rows = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars().all()
    if len(rows) != 1 or rows[0] not in {BASELINE, STEPS, PREVIOUS, HEAD}:
        raise ValueError("Unrecognized database revision")
    return str(rows[0])


def validate_head(connection: Connection, revision: str = HEAD) -> None:
    expected = reference(revision)
    actual = schema(connection)
    if any(actual.get(name) != ddl for name, ddl in expected.items()):
        raise ValueError("The database differs from its recorded revision")
    extras = actual.keys() - expected.keys()
    if extras:
        if "setup_system_v10_revision" not in extras:
            raise ValueError("Unexpected objects in the operational database")
        source = set(reference(V10))
        source.remove("operations")
        if extras != source | {"v10_operations"}:
            raise ValueError("Unexpected objects in the converted database")


def _upgrade(connection: Connection, path: Path, *, initialize: bool) -> Path | None:
    objects = schema(connection)
    revision = current(connection)
    if revision == HEAD:
        validate_head(connection)
        return None
    if initialize and not objects:
        command.upgrade(config(connection), HEAD)
        validate_head(connection)
        return None
    if initialize and objects:
        raise ValueError("Run setup-system migrate before opening this database")
    legacy = False
    v10 = False
    if objects:
        if revision == BASELINE:
            expected = {k: v for k, v in objects.items() if k != "alembic_version"}
            if expected != reference(BASELINE):
                raise ValueError("The ledger differs from its recorded baseline")
        elif revision in {STEPS, PREVIOUS}:
            validate_head(connection, revision)
        elif "setup_system_v10_revision" in objects:
            v10 = objects == reference(V10) and connection.exec_driver_sql(
                "SELECT version_num FROM setup_system_v10_revision"
            ).scalars().all() == [V10]
            if not v10:
                raise ValueError("Unrecognized operational store")
        elif objects == reference(BASELINE):
            legacy = True
        else:
            raise ValueError("Unrecognized database schema")
        if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise ValueError("Repair database references before migrating")
    saved = backup(path) if objects else None
    cfg = config(connection)
    if v10:
        connection.exec_driver_sql("ALTER TABLE operations RENAME TO v10_operations")
    if legacy:
        command.stamp(cfg, BASELINE)
    command.upgrade(cfg, PREVIOUS)
    if v10:
        from setup_system.upgrade.v10 import transfer

        transfer(connection)
    elif revision == STEPS and "v10_operations" in objects:
        from setup_system.upgrade.v10 import review_converted

        review_converted(connection)
    from setup_system.upgrade.preflight import require_settled_workers

    require_settled_workers(connection)
    command.upgrade(cfg, HEAD)
    validate_head(connection)
    if connection.exec_driver_sql("PRAGMA integrity_check").scalars().all() != ["ok"]:
        raise ValueError("The upgraded database failed its integrity check")
    if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
        raise ValueError("Database migration violated referential integrity")
    return saved


async def _locked_upgrade(engine: AsyncEngine, *, initialize: bool) -> Path | None:
    path = Path(engine.url.database or "")
    await anyio.to_thread.run_sync(prepare_file, engine)
    async with engine.connect() as connection:
        await connection.execution_options(setup_system_write=True)
        async with connection.begin():
            return await connection.run_sync(lambda c: _upgrade(c, path, initialize=initialize))


async def migrate(engine: AsyncEngine) -> Path | None:
    path = Path(engine.url.database or "")
    with schema_lock(path, exclusive=True):
        return await _locked_upgrade(engine, initialize=False)


@asynccontextmanager
async def runtime_schema(engine: AsyncEngine) -> AsyncIterator[None]:
    path = Path(engine.url.database or "")
    base = user_state_path("setup-system")
    legacy = (
        path == base / "v10" / "state.sqlite3"
        and "SETUP_SYSTEM_DATABASE_URL" not in os.environ
        and os.path.lexists(base / "resources.sqlite3")
    )
    if legacy and (not path.exists() or path.stat().st_size == 0):
        raise OperationError(
            FailureReport(
                code=ErrorCode.DATABASE_NEEDS_MIGRATION,
                stage="database",
                message=f"Retained ledger requires upgrade: {base / 'resources.sqlite3'}",
                hint="Run setup-system migrate before opening the default database.",
            )
        )
    if not path.exists() or path.stat().st_size == 0:
        with schema_lock(path, exclusive=True):
            await _locked_upgrade(engine, initialize=True)
    with ExitStack() as leases:
        original = base / "resources.sqlite3"
        if legacy:
            leases.enter_context(schema_lock(original, exclusive=True))
        leases.enter_context(schema_lock(path, exclusive=False))
        await anyio.to_thread.run_sync(prepare_file, engine)
        async with engine.connect() as connection:
            revision = await connection.run_sync(current)
            if revision != HEAD:
                raise OperationError(
                    FailureReport(
                        code=ErrorCode.DATABASE_NEEDS_MIGRATION,
                        stage="database",
                        message=f"Expected database revision {HEAD}, found {revision}.",
                        hint="Run setup-system migrate before opening this database.",
                    )
                )
            await connection.run_sync(validate_head)
            expected = None
            if legacy:
                expected = (
                    await connection.exec_driver_sql(
                        "SELECT source_sha256 FROM imported_ledgers WHERE source_path=?",
                        (str(original),),
                    )
                ).scalar_one_or_none()
        if legacy and (
            not expected or expected != await anyio.to_thread.run_sync(source_fingerprint, original)
        ):
            raise ValueError(
                "Two independent or diverged ledgers exist. Select the intended database "
                "with SETUP_SYSTEM_DATABASE_URL and keep both originals."
            )
        yield
