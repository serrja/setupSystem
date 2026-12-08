"""Declare validation errors without importing the types they validate."""

from __future__ import annotations

from pydantic_core import PydanticCustomError

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_NAME_MUST_BE_POSITIVE = ErrorDefinition(
    code="NAME_MUST_BE_POSITIVE",
    area=ErrorArea.INPUT_VALIDATION,
    message="Value must be a positive finite number of the required type",
)
ERROR_PATH_MUST_BE_ABSOLUTE = ErrorDefinition(
    code="PATH_MUST_BE_ABSOLUTE",
    area=ErrorArea.INPUT_VALIDATION,
    message="Path must be absolute",
)
ERROR_PLUGIN_IDENTIFIER_INVALID = ErrorDefinition(
    code="PLUGIN_IDENTIFIER_INVALID",
    area=ErrorArea.INPUT_VALIDATION,
    message="Expected a lowercase extension identifier",
)
ERROR_PROCESS_ARGV_INVALID = ErrorDefinition(
    code="PROCESS_ARGV_INVALID",
    area=ErrorArea.INPUT_VALIDATION,
    message="An executable is required and arguments must not contain NUL",
)
ERROR_PROCESS_ENVIRONMENT_INVALID = ErrorDefinition(
    code="PROCESS_ENVIRONMENT_INVALID",
    area=ErrorArea.INPUT_VALIDATION,
    message="Invalid process environment entry",
)


class SetupError(RuntimeError):
    def __init__(self, definition: ErrorDefinition, detail: str | None = None) -> None:
        self.definition = definition
        super().__init__(detail if detail is not None else definition.message)


def invalid(definition: ErrorDefinition) -> PydanticCustomError:
    return PydanticCustomError(definition.code, definition.message)


ERROR_PLATFORM_CONTEXT_UNAVAILABLE = ErrorDefinition(
    code="PLATFORM_CONTEXT_UNAVAILABLE",
    area=ErrorArea.PROVIDER_RESOLUTION,
    message="This action requires an enabled platform context provider",
)
