"""Public error declarations and factories."""

from __future__ import annotations

from .catalog import (
    ERROR_NAME_MUST_BE_POSITIVE,
    ERROR_PATH_MUST_BE_ABSOLUTE,
    ERROR_PLUGIN_IDENTIFIER_INVALID,
    ERROR_PROCESS_ARGV_INVALID,
    ERROR_PROCESS_ENVIRONMENT_INVALID,
    SetupError,
    invalid,
)

__all__ = (
    "ERROR_NAME_MUST_BE_POSITIVE",
    "ERROR_PATH_MUST_BE_ABSOLUTE",
    "ERROR_PLUGIN_IDENTIFIER_INVALID",
    "ERROR_PROCESS_ARGV_INVALID",
    "ERROR_PROCESS_ENVIRONMENT_INVALID",
    "SetupError",
    "invalid",
)
