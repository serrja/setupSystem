"""Errors for Debian's protected native operations."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_NATIVE_AUTHORIZATION_REQUIRED = ErrorDefinition(
    code="DEBIAN_NATIVE_AUTHORIZATION_REQUIRED",
    area=ErrorArea.AUTHORIZATION,
    message="The Debian helper requires authorization from the invoking user's terminal",
)
ERROR_NATIVE_REQUEST_TOO_LARGE = ErrorDefinition(
    code="DEBIAN_NATIVE_REQUEST_TOO_LARGE",
    area=ErrorArea.INPUT_VALIDATION,
    message="The reviewed Debian request exceeds the helper protocol limit",
)
