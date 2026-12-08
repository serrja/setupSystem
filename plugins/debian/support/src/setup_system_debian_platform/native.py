"""Access the installed platform integration using its protected tool."""

from __future__ import annotations

import tempfile
from pathlib import Path

from pydantic import JsonValue, TypeAdapter
from setup_system_plugin_linux.posix.system_paths import protected

from setup_system.sdk.processes import ThreadIO
from setup_system_debian_platform.system_facts import SystemSnapshot
from setup_system_debian_platform.tool import query, verify_resource

TOOL = Path("/usr/lib/setup-system/libexec/platform")

INSTALLED = Path("/usr/lib/setup-system")
NATIVE_PYTHON = Path("/var/lib/setup-system/python/bin/python")
NATIVE_ANSIBLE = Path("/var/lib/setup-system/python/bin/ansible-playbook")


def current_boot_identity(
    io: ThreadIO,
) -> str:
    return TypeAdapter(str).validate_python(query(io, TOOL, "boot"))


def current_target(
    io: ThreadIO,
) -> tuple[str, bool]:
    return TypeAdapter(tuple[str, bool]).validate_python(query(io, TOOL, "platform"))


def require_installed_resource(io: ThreadIO, source: Path, relative: str) -> None:
    verify_resource(io, TOOL, source, relative)


def run_native_play(
    io: ThreadIO, plugin: str, recipe: str, values: dict[str, JsonValue], method: str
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


def inspect_system(io: ThreadIO, home: Path) -> SystemSnapshot:
    return SystemSnapshot.model_validate(query(io, TOOL, "inspect", str(home)))


def observations(io: ThreadIO, home: Path) -> tuple[str, ...]:
    return TypeAdapter(tuple[str, ...]).validate_python(query(io, TOOL, "observations", str(home)))
