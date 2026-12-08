"""Own request identity and visible pages for a field's choice results."""

from __future__ import annotations

from setup_system.configuration.defaults import UI_CHOICE_PAGE_SIZE


class ChoiceResults:
    def __init__(self) -> None:
        self.generation = 0
        self.options: tuple[str, ...] = ()
        self.limit = UI_CHOICE_PAGE_SIZE

    def begin(self) -> int:
        self.generation += 1
        return self.generation

    def replace(self, options: list[str] | None) -> None:
        self.limit = UI_CHOICE_PAGE_SIZE
        self.options = tuple(options) if options is not None else ()

    def extend(self) -> None:
        self.limit += UI_CHOICE_PAGE_SIZE

    @property
    def has_more(self) -> bool:
        return len(self.options) > self.limit

    def visible(self) -> list[str]:
        return list(self.options[: self.limit])
