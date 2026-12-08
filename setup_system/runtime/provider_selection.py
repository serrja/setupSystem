"""Apply the configured provider choice to a set of eligible offers."""

from __future__ import annotations

from collections.abc import Mapping

from setup_system.errors.catalog import ERROR_PROVIDER_AMBIGUOUS, ERROR_PROVIDER_UNAVAILABLE
from setup_system.sdk.errors import SetupError


class ProviderSelection:
    def __init__(self, selection: Mapping[str, str]) -> None:
        self.selection = dict(selection)

    def choose[T](self, capability: str, offers: Mapping[str, T]) -> tuple[str, T] | None:
        selected = self.selection.get(capability)
        if selected is not None:
            if selected not in offers:
                raise SetupError(ERROR_PROVIDER_UNAVAILABLE, f"{capability}: {selected}")
            return selected, offers[selected]
        if len(offers) > 1:
            raise SetupError(ERROR_PROVIDER_AMBIGUOUS, f"{capability}: {', '.join(sorted(offers))}")
        return next(iter(offers.items()), None)
