"""Errors at the native regional boundary."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_NATIVE_AUTHORIZATION_REQUIRED = ErrorDefinition(
    code="REGIONAL_NATIVE_AUTHORIZATION_REQUIRED",
    area=ErrorArea.AUTHORIZATION,
    message="The installed regional operation requires system authorization",
)
ERROR_NATIVE_REQUEST_TOO_LARGE = ErrorDefinition(
    code="REGIONAL_NATIVE_REQUEST_TOO_LARGE",
    area=ErrorArea.INPUT_VALIDATION,
    message="The reviewed regional request exceeds the helper protocol limit",
)
ERROR_TARGET_REBOOTED = ErrorDefinition(
    code="REGIONAL_TARGET_REBOOTED",
    area=ErrorArea.PLUGIN_ACTION,
    message="The target rebooted since the regional change was reviewed",
)
ERROR_SELECTION_INVALID = ErrorDefinition(
    code="REGIONAL_SELECTION_INVALID",
    area=ErrorArea.INPUT_VALIDATION,
    message="Select an available regional setting and value",
)
ERROR_CONFIGURATION_AMBIGUOUS = ErrorDefinition(
    code="REGIONAL_CONFIGURATION_AMBIGUOUS",
    area=ErrorArea.PLUGIN_ACTION,
    message="The native regional configuration cannot be read or changed safely",
)
ERROR_CHANGE_STALE = ErrorDefinition(
    code="REGIONAL_CHANGE_STALE",
    area=ErrorArea.PLUGIN_ACTION,
    message="The regional setting or boot identity changed since review",
)
ERROR_READBACK_MISMATCH = ErrorDefinition(
    code="REGIONAL_READBACK_MISMATCH",
    area=ErrorArea.PLUGIN_ACTION,
    message="The regional setting readback did not match the reviewed change",
)
ERROR_APPLY_FAILED = ErrorDefinition(
    code="REGIONAL_APPLY_FAILED",
    area=ErrorArea.PLUGIN_ACTION,
    message="Applying the regional setting failed. Inspect the system for partial changes.",
)
