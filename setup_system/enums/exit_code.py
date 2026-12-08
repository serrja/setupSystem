"""Stable process status codes for the setup-system CLI."""

from __future__ import annotations

from enum import IntEnum, unique


@unique
class ExitCode(IntEnum):
    SUCCESS = 0
    CLI_USAGE_ERROR = 2
    CONFIGURATION_ERROR = 10
    INPUT_VALIDATION_ERROR = 11
    PLUGIN_DISCOVERY_ERROR = 20
    PLUGIN_LOAD_ERROR = 21
    PROVIDER_RESOLUTION_ERROR = 22
    DOWNLOAD_ERROR = 30
    PACKAGE_CONNECTION_ERROR = 31
    PLUGIN_ACTION_ERROR = 40
    AUTHORIZATION_ERROR = 41
    PROCESS_EXECUTION_ERROR = 42
    SETTINGS_STORAGE_ERROR = 50
    UI_ERROR = 60
    INTERNAL_ERROR = 70
    INTERRUPTED = 130
