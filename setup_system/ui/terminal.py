"""Write terminal controls through the application's original interactive output."""

from __future__ import annotations

import sys

from rich.console import Console


class Terminal:
    def __init__(self) -> None:
        self.console = Console(file=sys.stdout)

    def clear(self) -> None:
        if self.console.is_terminal and not self.console.is_dumb_terminal:
            self.console.clear()
