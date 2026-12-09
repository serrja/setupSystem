"""Semantic host errors shared by orchestration and infrastructure."""

from __future__ import annotations

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_PLUGIN_METADATA_INVALID = ErrorDefinition(
    code="PLUGIN_METADATA_INVALID",
    area=ErrorArea.PLUGIN_DISCOVERY,
    message="An installed extension has invalid metadata",
)
ERROR_PLUGIN_IDENTIFIER_DUPLICATE = ErrorDefinition(
    code="PLUGIN_IDENTIFIER_DUPLICATE",
    area=ErrorArea.PLUGIN_DISCOVERY,
    message="Installed extension identities or environment prefixes conflict",
)
ERROR_PLUGIN_LOAD_FAILED = ErrorDefinition(
    code="PLUGIN_LOAD_FAILED",
    area=ErrorArea.PLUGIN_LOAD,
    message="The installed extension factory could not be loaded",
)
ERROR_PLUGIN_UNKNOWN = ErrorDefinition(
    code="PLUGIN_UNKNOWN",
    area=ErrorArea.PLUGIN_DISCOVERY,
    message="Unknown installed extension",
)
ERROR_PROVIDER_UNAVAILABLE = ErrorDefinition(
    code="PROVIDER_UNAVAILABLE",
    area=ErrorArea.PROVIDER_RESOLUTION,
    message="The required provider is unavailable",
)
ERROR_PROVIDER_AMBIGUOUS = ErrorDefinition(
    code="PROVIDER_AMBIGUOUS",
    area=ErrorArea.PROVIDER_RESOLUTION,
    message="Select an explicit provider",
)
ERROR_DOWNLOAD_FAILED = ErrorDefinition(
    code="DOWNLOAD_FAILED",
    area=ErrorArea.DOWNLOAD,
    message="Artifact download failed",
)
ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED = ErrorDefinition(
    code="DOWNLOAD_ORIGIN_NOT_ALLOWED",
    area=ErrorArea.DOWNLOAD,
    message="Download source is outside the configured HTTPS origins",
)
ERROR_DOWNLOAD_WHEEL_FILENAME_INVALID = ErrorDefinition(
    code="DOWNLOAD_WHEEL_FILENAME_INVALID",
    area=ErrorArea.INPUT_VALIDATION,
    message="Expected a safe wheel filename",
)
ERROR_DOWNLOAD_CHECKSUM_MISMATCH = ErrorDefinition(
    code="DOWNLOAD_CHECKSUM_MISMATCH",
    area=ErrorArea.DOWNLOAD,
    message="Artifact SHA-256 differs from the expected digest",
)
ERROR_DOWNLOAD_BUDGET_EXCEEDED = ErrorDefinition(
    code="DOWNLOAD_BUDGET_EXCEEDED",
    area=ErrorArea.DOWNLOAD,
    message="Artifact exceeds the configured download budget",
)
ERROR_PACKAGE_TOOL_VERSION_UNSUPPORTED = ErrorDefinition(
    code="PACKAGE_TOOL_VERSION_UNSUPPORTED",
    area=ErrorArea.PACKAGE_CONNECTION,
    message="uv did not report a supported version",
)
ERROR_PACKAGE_ENVIRONMENT_UNMANAGED = ErrorDefinition(
    code="PACKAGE_ENVIRONMENT_UNMANAGED",
    area=ErrorArea.PACKAGE_CONNECTION,
    message="Start setup-system from a marked application environment before connecting a wheel",
)
ERROR_UI_TERMINAL_REQUIRED = ErrorDefinition(
    code="UI_TERMINAL_REQUIRED",
    area=ErrorArea.UI,
    message="The Textual interface needs an interactive terminal",
)


ERROR_PACKAGE_REVIEW_REQUIRED = ErrorDefinition(
    code="PACKAGE_REVIEW_REQUIRED",
    area=ErrorArea.PACKAGE_CONNECTION,
    message="Download and review a wheel before connecting it",
)
ERROR_HOST_CONFIGURATION_INVALID = ErrorDefinition(
    code="HOST_CONFIGURATION_INVALID",
    area=ErrorArea.CONFIGURATION,
    message="Could not load setup-system settings",
)
ERROR_UI_FAILED = ErrorDefinition(
    code="UI_FAILED",
    area=ErrorArea.UI,
    message="The Textual session ended with a fatal error",
)

ERROR_CONFIGURATION_VALUE_INVALID = ErrorDefinition(
    code="CONFIGURATION_VALUE_INVALID",
    area=ErrorArea.CONFIGURATION,
    message="Missing, invalid or unknown environment setting",
)
ERROR_DOTENV_REQUIRED = ErrorDefinition(
    code="DOTENV_REQUIRED",
    area=ErrorArea.SETTINGS_STORAGE,
    message="Select a dotenv document with --env-file or SETUP_SYSTEM_ENV_FILE",
)
ERROR_DOTENV_CONFLICT = ErrorDefinition(
    code="DOTENV_CONFLICT",
    area=ErrorArea.SETTINGS_STORAGE,
    message="The dotenv document changed. Reload it before saving.",
)
ERROR_DOTENV_INVALID = ErrorDefinition(
    code="DOTENV_INVALID",
    area=ErrorArea.CONFIGURATION,
    message="The dotenv document contains an invalid entry",
)
ERROR_DOTENV_IO = ErrorDefinition(
    code="DOTENV_IO",
    area=ErrorArea.SETTINGS_STORAGE,
    message="Could not read or write the selected dotenv document",
)

ERROR_INSPECTION_UNAVAILABLE = ErrorDefinition(
    code="INSPECTION_UNAVAILABLE",
    area=ErrorArea.PROVIDER_RESOLUTION,
    message="The extension does not expose executable inspection",
)

ERROR_ACTION_HANDLER_UNAVAILABLE = ErrorDefinition(
    code="ACTION_HANDLER_UNAVAILABLE",
    area=ErrorArea.PLUGIN_LOAD,
    message="The extension does not expose a handler for this action stage",
)
