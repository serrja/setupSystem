"""Host error definitions and status boundary."""

from __future__ import annotations

from setup_system.enums.exit_code import ExitCode

from .exit_status import exit_status

__all__ = (
    "ExitCode",
    "exit_status",
)
