"""Sanitized diagnostics for plugin results."""

from setup_system_sdk.adapters.failure_reporting import describe_failure, failure_report
from setup_system_sdk.adapters.redaction import clean


class PartialApplyError(RuntimeError):
    """A stage changed managed state before reporting its error."""


def error_text(error: BaseException | str) -> str:
    if isinstance(error, str):
        return clean(error)
    return describe_failure(failure_report(error, stage="execute"))
