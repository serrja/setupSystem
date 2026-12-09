"""Revalidate one regional value at the installed privilege boundary."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from setup_system_debian_platform.native import (
    current_boot_identity,
    current_target,
    verify_installed_backend,
)

from setup_system.sdk.errors import SetupError
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_regional.native_errors import (
    ERROR_NATIVE_AUTHORIZATION_REQUIRED,
    ERROR_NATIVE_REQUEST_TOO_LARGE,
    ERROR_TARGET_REBOOTED,
)

from . import regional
from .models import Confirmation


def apply(io: ThreadIO, change: Confirmation) -> None:
    if os.geteuid() != 0 or not current_target(io)[1]:
        raise SetupError(ERROR_NATIVE_AUTHORIZATION_REQUIRED)
    verify_installed_backend(io, Path(__file__))
    if current_boot_identity(io) != change.boot:
        raise SetupError(ERROR_TARGET_REBOOTED)
    regional.apply(io, change.setting, change.value, change.before)


def main(
    io: ThreadIO,
) -> None:
    data = sys.stdin.buffer.read(16385)
    if len(data) > 16384:
        raise SetupError(ERROR_NATIVE_REQUEST_TOO_LARGE)
    apply(io, Confirmation.model_validate_json(data))
