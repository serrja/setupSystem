"""Contain Textual's private fatal hook in one adapter for versions without a public hook."""

from setup_system_sdk.contracts.failures import FailureReport
from textual.app import App

from setup_system.errors import normalize_failure, with_journal_error


class SafeApp[Result](App[Result]):
    fatal_report: FailureReport | None = None

    def _handle_exception(self, error: Exception) -> None:
        """Restore Textual's terminal and print one safe fatal result on exit."""
        detail = normalize_failure(error, stage="ui")
        journal = getattr(getattr(self, "services", None), "journal", None)
        if journal is not None:
            try:
                journal.record_failure(detail, error, stage="ui")
            except Exception as storage_error:
                detail = with_journal_error(detail, storage_error)
        self.fatal_report = detail
        self.exit(return_code=1)
