"""Errors at the native greeter boundary."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_NATIVE_AUTHORIZATION_REQUIRED = ErrorDefinition(
    code="GREETER_NATIVE_AUTHORIZATION_REQUIRED",
    area=ErrorArea.AUTHORIZATION,
    message="The installed greeter operation requires system authorization",
)
ERROR_NATIVE_REQUEST_TOO_LARGE = ErrorDefinition(
    code="GREETER_NATIVE_REQUEST_TOO_LARGE",
    area=ErrorArea.INPUT_VALIDATION,
    message="The reviewed greeter request exceeds the helper protocol limit",
)
