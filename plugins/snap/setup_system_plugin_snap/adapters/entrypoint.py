"""Run the protected installed snap operation."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import anyio
from setup_system_debian_platform.native import verify_installed_backend

from setup_system.sdk.errors import SetupError
from setup_system.sdk.processes import ThreadIO
from setup_system.standalone import load_settings, native_main
from setup_system_plugin_snap.configuration.settings import Settings
from setup_system_plugin_snap.integration_actions import ApprovedChange, apply
from setup_system_plugin_snap.native_errors import (
    ERROR_NATIVE_AUTHORIZATION_REQUIRED,
    ERROR_NATIVE_REQUEST_TOO_LARGE,
)


def entry(io: ThreadIO) -> None:
    if os.geteuid() != 0:
        raise SetupError(ERROR_NATIVE_AUTHORIZATION_REQUIRED)
    verify_installed_backend(io, Path(__file__))
    data = sys.stdin.buffer.read(65537)
    if len(data) > 65536:
        raise SetupError(ERROR_NATIVE_REQUEST_TOO_LARGE)
    anyio.from_thread.run(
        apply, io, load_settings(Settings), ApprovedChange.model_validate_json(data).approval
    )


if __name__ == "__main__":
    native_main(entry)
