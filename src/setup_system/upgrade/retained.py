"""Start a single historical recovery through an explicitly pinned host runtime."""

import os
from enum import StrEnum
from importlib.resources import files
from pathlib import Path
from uuid import UUID

from platformdirs import user_state_path
from setup_system_sdk.operations.files.generations import fingerprint, generation_lock
from setup_system_sdk.operations.files.user_storage import safe_file
from sqlalchemy.engine import URL, make_url

from setup_system.configuration.settings import Settings


class RepairAction(StrEnum):
    INSPECT = "inspect"
    RESUME = "resume"
    ROLLBACK = "rollback"
    RECONCILE = "reconcile"
    MIGRATE = "migrate"


def retained_database() -> str:
    """Select an existing original ledger before starting a historical executable."""
    if "SETUP_SYSTEM_DATABASE_URL" in os.environ:
        database = make_url(Settings().database_url.get_secret_value()).database
        if not database:
            raise ValueError("Select the existing original ledger with SETUP_SYSTEM_DATABASE_URL")
        path = Path(database)
    else:
        root = user_state_path("setup-system")
        sources = [
            path
            for path in (root / "v10/state.sqlite3", root / "resources.sqlite3")
            if os.path.lexists(path)
        ]
        if len(sources) != 1:
            raise ValueError(
                "Retained repair needs one existing original ledger. Select its absolute path "
                "with SETUP_SYSTEM_DATABASE_URL."
            )
        path = sources[0]
    safe_file(path, os.getuid())
    with path.open("rb") as stream:
        if stream.read(16) != b"SQLite format 3\0":
            raise ValueError("Retained repair needs an initialized original SQLite ledger")
    return URL.create("sqlite+aiosqlite", database=str(path)).render_as_string()


def repair(
    runtime: Path, expected_sha256: str, action: RepairAction, operation: UUID | None
) -> int:
    import subprocess

    if os.getuid() == 0 or os.getuid() != os.geteuid():
        raise ValueError("Run retained recovery as the owner of the operation")
    if (operation is None) != (action is RepairAction.MIGRATE):
        raise ValueError("Specify one original operation UUID for recovery")
    if not runtime.is_absolute() or runtime.is_symlink() or runtime.resolve() != runtime:
        raise ValueError("Select the real absolute path of the retained host environment")
    database_url = retained_database()
    config = runtime / "pyvenv.cfg"
    with generation_lock(runtime, exclusive=False):
        if fingerprint(runtime) != expected_sha256:
            raise ValueError("Retained host environment differs from its approved SHA-256")
        if (
            not config.is_file()
            or "include-system-site-packages = false" not in config.read_text().lower()
        ):
            raise ValueError("Retained repair requires an isolated host environment")
        bridge = files("setup_system.upgrade").joinpath("retained_bridge.py")
        args = [str(runtime / "bin/python"), "-I", "-B", str(bridge), action.value]
        if operation:
            args.append(str(operation))
        environment = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        environment["SETUP_SYSTEM_DATABASE_URL"] = database_url
        return subprocess.call(args, env=environment)
