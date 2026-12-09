"""Own request identity and visible pages for a field's choice results."""

from __future__ import annotations

from typing import NamedTuple


class ChoicePolicy(NamedTuple):
    page_size: int
    debounce_seconds: float


class ChoiceResults:
    def __init__(self, page_size: int) -> None:
        self.page_size = page_size
        self.generation = 0
        self.options: tuple[str, ...] = ()
        self.limit = self.page_size

    def begin(self) -> int:
        self.generation += 1
        return self.generation

    def replace(self, options: list[str] | None) -> None:
        self.limit = self.page_size
        self.options = tuple(options) if options is not None else ()

    def extend(self) -> None:
        self.limit += self.page_size

    @property
    def has_more(self) -> bool:
        return len(self.options) > self.limit

    def visible(self) -> list[str]:
        return list(self.options[: self.limit])
