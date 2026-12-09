"""Run the protected installed plymouth operation."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from setup_system_debian_platform.native import verify_installed_backend

from setup_system.sdk.errors import SetupError
from setup_system.sdk.processes import ThreadIO
from setup_system.standalone import native_main
from setup_system_plugin_plymouth.actions import apply_boot
from setup_system_plugin_plymouth.models import Confirmation
from setup_system_plugin_plymouth.native_errors import (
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
    apply_boot(io, Confirmation.model_validate_json(data))


if __name__ == "__main__":
    native_main(entry)
