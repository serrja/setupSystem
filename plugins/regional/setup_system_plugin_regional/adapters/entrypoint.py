"""Run the protected installed regional operation."""

from __future__ import annotations

import os
from pathlib import Path

from setup_system_debian_platform.native import verify_installed_backend

from setup_system.sdk.errors import SetupError
from setup_system.sdk.processes import ThreadIO
from setup_system.standalone import native_main
from setup_system_plugin_regional.change import main as apply
from setup_system_plugin_regional.native_errors import (
    ERROR_NATIVE_AUTHORIZATION_REQUIRED,
)


def entry(io: ThreadIO) -> None:
    if os.geteuid() != 0:
        raise SetupError(ERROR_NATIVE_AUTHORIZATION_REQUIRED)
    verify_installed_backend(io, Path(__file__))
    apply(io)


if __name__ == "__main__":
    native_main(entry)
