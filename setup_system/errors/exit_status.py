"""Translate semantic failure areas into host CLI status codes."""

from __future__ import annotations

from pydantic import ValidationError

from setup_system.enums.exit_code import ExitCode
from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors import SetupError
from setup_system.sdk.errors.process import ProcessError

_EXIT_CODES = {
    ErrorArea.CONFIGURATION: ExitCode.CONFIGURATION_ERROR,
    ErrorArea.INPUT_VALIDATION: ExitCode.INPUT_VALIDATION_ERROR,
    ErrorArea.PLUGIN_DISCOVERY: ExitCode.PLUGIN_DISCOVERY_ERROR,
    ErrorArea.PLUGIN_LOAD: ExitCode.PLUGIN_LOAD_ERROR,
    ErrorArea.PROVIDER_RESOLUTION: ExitCode.PROVIDER_RESOLUTION_ERROR,
    ErrorArea.DOWNLOAD: ExitCode.DOWNLOAD_ERROR,
    ErrorArea.PACKAGE_CONNECTION: ExitCode.PACKAGE_CONNECTION_ERROR,
    ErrorArea.PLUGIN_ACTION: ExitCode.PLUGIN_ACTION_ERROR,
    ErrorArea.AUTHORIZATION: ExitCode.AUTHORIZATION_ERROR,
    ErrorArea.PROCESS_EXECUTION: ExitCode.PROCESS_EXECUTION_ERROR,
    ErrorArea.SETTINGS_STORAGE: ExitCode.SETTINGS_STORAGE_ERROR,
    ErrorArea.UI: ExitCode.UI_ERROR,
    ErrorArea.INTERNAL: ExitCode.INTERNAL_ERROR,
}


def exit_status(error: Exception) -> ExitCode:
    if isinstance(error, SetupError):
        return _EXIT_CODES[error.definition.area]
    if isinstance(error, ProcessError):
        return ExitCode.PROCESS_EXECUTION_ERROR
    if isinstance(error, ValidationError):
        return ExitCode.INPUT_VALIDATION_ERROR
    return ExitCode.INTERNAL_ERROR
