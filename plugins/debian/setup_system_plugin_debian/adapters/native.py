"""Invoke one reviewed, package-owned operation with OS authorization."""

from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryFile

from pydantic import JsonValue, TypeAdapter
from setup_system_debian_platform.native import NativeOperation

from setup_system.sdk.errors import SetupError
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_debian.adapters.layout import INSTALLED, NATIVE_PYTHON, verify_installation
from setup_system_plugin_debian.errors.native import (
    ERROR_NATIVE_AUTHORIZATION_REQUIRED,
    ERROR_NATIVE_REQUEST_TOO_LARGE,
)

_PAYLOAD = TypeAdapter(dict[str, JsonValue])
_ENTRY_POINTS = {
    NativeOperation.PACKAGES: ("setup_system_plugin_debian.adapters.apt", "apply"),
    NativeOperation.CLEANUP: ("setup_system_plugin_debian.adapters.cleanup",),
    NativeOperation.GREETER: ("setup_system_plugin_greeter.adapters.entrypoint",),
    NativeOperation.PLYMOUTH: ("setup_system_plugin_plymouth.adapters.entrypoint",),
    NativeOperation.REGIONAL: ("setup_system_plugin_regional.adapters.entrypoint",),
    NativeOperation.SNAP: ("setup_system_plugin_snap.adapters.entrypoint",),
}


def run_native_operation(
    io: ThreadIO, operation: NativeOperation, values: dict[str, JsonValue]
) -> None:
    if os.geteuid() == 0 or not os.isatty(0):
        raise SetupError(ERROR_NATIVE_AUTHORIZATION_REQUIRED)
    verify_installation(io, INSTALLED)
    io.native_files.protected(Path("/etc/setup-system/runtime.env"), directory=False)
    payload = _PAYLOAD.dump_json(values)
    if len(payload) > 65536:
        raise SetupError(ERROR_NATIVE_REQUEST_TOO_LARGE)
    # sudo reads the password on its controlling terminal. Only the reviewed
    # request is readable on stdin by the selected module.
    with TemporaryFile() as request:
        request.write(payload)
        request.seek(0)
        io.command(
            [
                "/usr/bin/sudo",
                "-p",
                "SUDO password: ",
                "--",
                "/usr/bin/env",
                "-i",
                "PATH=/usr/bin:/bin",
                "LC_ALL=C.UTF-8",
                "SETUP_SYSTEM_ENV_FILE=/etc/setup-system/runtime.env",
                str(NATIVE_PYTHON),
                "-I",
                "-B",
                "-m",
                *_ENTRY_POINTS[operation],
            ],
            cwd="/",
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
            foreground=True,
            stdin=request.fileno(),
            output_fd=1,
            check=True,
        )
