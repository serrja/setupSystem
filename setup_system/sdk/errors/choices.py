"""Failures in named extension choice providers."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.catalog import SetupError
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_CHOICE_PROVIDER_UNKNOWN = ErrorDefinition(
    code="CHOICE_PROVIDER_UNKNOWN",
    area=ErrorArea.PROVIDER_RESOLUTION,
    message="The extension does not expose this choice provider",
)


class UnknownChoiceProviderError(SetupError):
    def __init__(self, provider: str) -> None:
        super().__init__(ERROR_CHOICE_PROVIDER_UNKNOWN, provider)
