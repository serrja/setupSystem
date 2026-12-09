"""APT source validation errors."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_APT_SOURCE_MISSING = ErrorDefinition(
    code="DEBIAN_APT_SOURCE_MISSING",
    area=ErrorArea.CONFIGURATION,
    message="The administrator-approved signed APT source is missing",
)
ERROR_APT_SOURCE_UNSAFE = ErrorDefinition(
    code="DEBIAN_APT_SOURCE_UNSAFE",
    area=ErrorArea.CONFIGURATION,
    message="The APT source must use protected HTTPS deb822 entries with protected keyrings",
)


ERROR_APT_ACTION_UNAPPROVED = ErrorDefinition(
    code="DEBIAN_APT_ACTION_UNAPPROVED",
    area=ErrorArea.AUTHORIZATION,
    message="The package source is approved only for installation",
)
