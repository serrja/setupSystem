"""Show received diagnostic text immediately with keyboard navigation."""

from __future__ import annotations

from typing import ClassVar

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, TextArea

from setup_system.sdk.models.error_report import ErrorReport
from setup_system.ui.bindings import CLOSE_BINDINGS


class ErrorTextArea(TextArea):
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("home", "report_start", show=False, priority=True),
        Binding("end", "report_end", show=False, priority=True),
    ]

    def action_report_start(self) -> None:
        self.move_cursor((0, 0))

    def action_report_end(self) -> None:
        self.move_cursor(self.document.end)


class ErrorDialog(ModalScreen[None]):
    BINDINGS: ClassVar[list[BindingType]] = CLOSE_BINDINGS

    def __init__(self, report: ErrorReport) -> None:
        super().__init__()
        self.report = report

    def compose(self) -> ComposeResult:
        with Vertical(id="error-dialog", classes="dialog"):
            yield ErrorTextArea(self.report.text, id="error-text", read_only=True, soft_wrap=True)
            yield Button("Close error", id="close-error")

    def on_mount(self) -> None:
        self.query_one(TextArea).focus()

    @on(Button.Pressed, "#close-error")
    def action_close(self) -> None:
        self.dismiss()
