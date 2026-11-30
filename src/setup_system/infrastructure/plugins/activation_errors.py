"""Activation stages and failures produced by release verification."""

from enum import StrEnum

from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import FailureReport, OperationError


class ActivationStage(StrEnum):
    DESCRIPTOR = "descriptor"
    DOWNLOAD = "download"
    ARCHIVE = "wheel_archive"
    CLOSURE = "dependency_closure"
    INSTALLER = "installer"
    CREATE = "create_environment"
    INSTALL = "install_wheels"
    DEPENDENCIES = "check_dependencies"
    BACKEND = "validate_backend"
    SETTINGS = "validate_settings"
    SEAL = "seal_generation"
    PUBLISH = "publish_generation"


def activation_error(code: ErrorCode, stage: ActivationStage, message: str) -> OperationError:
    return OperationError(FailureReport(code=code, stage=stage.value, message=message))
