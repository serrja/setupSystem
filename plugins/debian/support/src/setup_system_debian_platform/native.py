"""Access the installed platform integration using its protected tool."""

from __future__ import annotations

import tempfile
from enum import StrEnum
from pathlib import Path

from pydantic import JsonValue, TypeAdapter

from setup_system.sdk.processes import ThreadIO
from setup_system_debian_platform.system_facts import SystemSnapshot
from setup_system_debian_platform.tool import query

TOOL = Path("/var/lib/setup-system/python/bin/setup-system-platform")

INSTALLED = Path("/usr/lib/setup-system")
NATIVE_PYTHON = Path("/var/lib/setup-system/python/bin/python")


def current_boot_identity(
    io: ThreadIO,
) -> str:
    return TypeAdapter(str).validate_python(query(io, TOOL, "boot"))


def current_target(
    io: ThreadIO,
) -> tuple[str, bool]:
    return TypeAdapter(tuple[str, bool]).validate_python(query(io, TOOL, "platform"))


def verify_installed_backend(io: ThreadIO, module_file: Path) -> None:
    if query(io, TOOL, "verify-backend", str(module_file)) is not True:
        raise ValueError("The installed backend could not be verified")


class NativeOperation(StrEnum):
    PACKAGES = "packages"
    CLEANUP = "cleanup"
    GREETER = "greeter"
    PLYMOUTH = "plymouth"
    REGIONAL = "regional"
    SNAP = "snap"


def run_native_operation(
    io: ThreadIO, operation: NativeOperation, values: dict[str, JsonValue]
) -> None:
    io.native_files.protected(TOOL, directory=False)
    payload = TypeAdapter(dict[str, JsonValue]).dump_json(values)
    if len(payload) > 65536:
        raise ValueError("Native request exceeds its limit")
    with tempfile.TemporaryFile() as channel:
        channel.write(payload)
        channel.seek(0)
        io.command(
            [str(TOOL), "apply", operation, str(channel.fileno())],
            pass_fds=(channel.fileno(),),
            foreground=True,
            stdin=0,
            output_fd=1,
            env={
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C.UTF-8",
                "SETUP_SYSTEM_ENV_FILE": "/etc/setup-system/runtime.env",
            },
            check=True,
        )


def inspect_system(io: ThreadIO, home: Path) -> SystemSnapshot:
    return SystemSnapshot.model_validate(query(io, TOOL, "inspect", str(home)))


def observations(io: ThreadIO, home: Path) -> tuple[str, ...]:
    return TypeAdapter(tuple[str, ...]).validate_python(query(io, TOOL, "observations", str(home)))
