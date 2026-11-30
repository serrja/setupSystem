"""Access the installed platform integration using its protected tool."""

import tempfile
from pathlib import Path

from pydantic import JsonValue, TypeAdapter
from setup_system_sdk.adapters.posix.system_paths import protected
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO

from setup_system_debian_platform.system_facts import SystemSnapshot
from setup_system_debian_platform.tool import query, verify_resource

TOOL = Path("/usr/lib/setup-system/libexec/platform")

INSTALLED = Path("/usr/lib/setup-system")
NATIVE_PYTHON = Path("/var/lib/setup-system/active/native/bin/python")
NATIVE_ANSIBLE = Path("/var/lib/setup-system/active/native/bin/ansible-playbook")


def current_boot_identity(
    io: WorkerThreadIO,
) -> str:
    return TypeAdapter(str).validate_python(query(io, TOOL, "boot"))


def current_target(
    io: WorkerThreadIO,
) -> tuple[str, bool]:
    return TypeAdapter(tuple[str, bool]).validate_python(query(io, TOOL, "platform"))


def require_installed_resource(io: WorkerThreadIO, source: Path, relative: str) -> None:
    verify_resource(io, TOOL, source, relative)


def run_native_play(
    io: WorkerThreadIO, plugin: str, recipe: str, values: dict[str, JsonValue], method: str
) -> None:
    protected(TOOL, directory=False)
    payload = TypeAdapter(dict[str, JsonValue]).dump_json(values)
    if len(payload) > 65536:
        raise ValueError("Native request exceeds its limit")
    with tempfile.TemporaryFile() as channel:
        channel.write(payload)
        channel.seek(0)
        io.command(
            [str(TOOL), "play", plugin, recipe, method, str(channel.fileno())],
            pass_fds=(channel.fileno(),),
            foreground=True,
            stdin=0,
            output_fd=1,
            check=True,
        )


def inspect_system(io: WorkerThreadIO, home: Path) -> SystemSnapshot:
    return SystemSnapshot.model_validate(query(io, TOOL, "inspect", str(home)))


def observations(io: WorkerThreadIO, home: Path) -> tuple[str, ...]:
    return TypeAdapter(tuple[str, ...]).validate_python(query(io, TOOL, "observations", str(home)))
