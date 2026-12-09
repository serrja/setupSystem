"""Failures originating in the native Linux authorization mechanism."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition
from setup_system.sdk.errors.process import ProcessFailedError

ERROR_AUTHORIZATION_ACCOUNT = ErrorDefinition(
    code="LINUX_AUTHORIZATION_ACCOUNT",
    area=ErrorArea.AUTHORIZATION,
    message="The system action requires the verified invoking account's home directory",
)
ERROR_AUTHORIZATION_HELPER = ErrorDefinition(
    code="LINUX_AUTHORIZATION_HELPER",
    area=ErrorArea.AUTHORIZATION,
    message="The installed native system action helper is unavailable",
)
ERROR_AUTHORIZATION_REJECTED = ErrorDefinition(
    code="LINUX_AUTHORIZATION_REJECTED",
    area=ErrorArea.AUTHORIZATION,
    message="The system helper could not accept the authorization response",
)
ERROR_AUTHORIZATION_REQUEST_TOO_LARGE = ErrorDefinition(
    code="LINUX_AUTHORIZATION_REQUEST_TOO_LARGE",
    area=ErrorArea.INPUT_VALIDATION,
    message="The reviewed action exceeds the native request limit",
)
ERROR_NATIVE_ACTION_FAILED = ErrorDefinition(
    code="LINUX_NATIVE_ACTION_FAILED",
    area=ErrorArea.AUTHORIZATION,
    message="The native system action helper failed",
)


class NativeActionFailedError(ProcessFailedError):
    descriptor = ERROR_NATIVE_ACTION_FAILED
