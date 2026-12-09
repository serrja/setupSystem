"""Errors at the native snap boundary."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_NATIVE_AUTHORIZATION_REQUIRED = ErrorDefinition(
    code="SNAP_NATIVE_AUTHORIZATION_REQUIRED",
    area=ErrorArea.AUTHORIZATION,
    message="The installed snap operation requires system authorization",
)
ERROR_NATIVE_REQUEST_TOO_LARGE = ErrorDefinition(
    code="SNAP_NATIVE_REQUEST_TOO_LARGE",
    area=ErrorArea.INPUT_VALIDATION,
    message="The reviewed snap request exceeds the helper protocol limit",
)


ERROR_STORE_URL_INVALID = ErrorDefinition(
    code="SNAP_STORE_URL_INVALID",
    area=ErrorArea.CONFIGURATION,
    message="The Store URL must be an HTTPS path ending with a slash and contain no credentials",
)
