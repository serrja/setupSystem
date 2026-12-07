"""Render received diagnostics immediately as plain text."""

from __future__ import annotations

from rich.text import Text
from textual.widgets import RichLog

from setup_system.sdk.diagnostics import ErrorView


class ErrorPanel(RichLog):
    def __init__(self) -> None:
        super().__init__(
            id="errors", markup=False, highlight=False, min_width=1, wrap=True, auto_scroll=False
        )

    def show(self, error: ErrorView) -> None:
        self.clear()
        self.display = True
        self.write(Text(error.text))
        self.scroll_home(animate=False)
