"""Classify host-specific failures at their presentation boundary."""

from uuid import UUID

from setup_system_sdk.adapters.failure_reporting import failure_report
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import FailureReport
from sqlalchemy.exc import SQLAlchemyError


def normalize_failure(
    failure: BaseException,
    *,
    stage: str,
    operation_id: UUID | None = None,
    component: str | None = None,
) -> FailureReport:
    code = (
        ErrorCode.STORAGE_UNAVAILABLE
        if isinstance(failure, SQLAlchemyError)
        else ErrorCode.INTERNAL_ERROR
    )
    return failure_report(
        failure, stage=stage, operation_id=operation_id, component=component, default_code=code
    )


def with_journal_error(detail: FailureReport, failure: Exception) -> FailureReport:
    secondary = failure_report(
        failure, stage="diagnostic_storage", default_code=ErrorCode.STORAGE_UNAVAILABLE
    )
    return detail.model_copy(update={"related": (*detail.related, secondary)})
