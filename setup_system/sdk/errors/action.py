"""An action failure already captured as a sanitized report."""

from __future__ import annotations

from setup_system.sdk.models.error_report import ErrorReport


class ActionError(RuntimeError):
    def __init__(self, view: ErrorReport) -> None:
        super().__init__(view.text)
        self.view = view
