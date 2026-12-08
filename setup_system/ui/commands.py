"""Associate Textual commands and toolbar buttons with availability policies."""

from __future__ import annotations

from collections.abc import Callable


class Command:
    def __init__(
        self,
        run: Callable[[], object],
        why_disabled: Callable[[], str | None],
        button: str | None = None,
    ) -> None:
        self.run = run
        self.why_disabled = why_disabled
        self.button = button

    def available(self) -> bool:
        return self.why_disabled() is None

    def invoke(self) -> None:
        if self.available():
            self.run()
