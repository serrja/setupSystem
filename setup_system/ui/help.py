"""Display the extension's installed help."""

from __future__ import annotations

from typing import ClassVar

from textual import on
from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Markdown

from setup_system.ui.bindings import CLOSE_BINDINGS


class Help(ModalScreen[None]):
    BINDINGS: ClassVar[list[BindingType]] = CLOSE_BINDINGS

    def __init__(self, content: str) -> None:
        super().__init__()
        self.content = content

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="dialog"):
            yield Markdown(self.content, open_links=False)
            yield Button("Close help", id="help-close")

    @on(Button.Pressed, "#help-close")
    def action_close(self) -> None:
        self.dismiss()
