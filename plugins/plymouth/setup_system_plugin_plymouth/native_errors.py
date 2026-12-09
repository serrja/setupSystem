"""Errors at the native plymouth boundary."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_NATIVE_AUTHORIZATION_REQUIRED = ErrorDefinition(
    code="PLYMOUTH_NATIVE_AUTHORIZATION_REQUIRED",
    area=ErrorArea.AUTHORIZATION,
    message="The installed plymouth operation requires system authorization",
)
ERROR_NATIVE_REQUEST_TOO_LARGE = ErrorDefinition(
    code="PLYMOUTH_NATIVE_REQUEST_TOO_LARGE",
    area=ErrorArea.INPUT_VALIDATION,
    message="The reviewed plymouth request exceeds the helper protocol limit",
)
