"""Process environment instructions supplied by a platform provider."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Protocol


class EnvironmentService(Protocol):
    def for_process(
        self,
        *,
        inherit: bool = True,
        overrides: Mapping[str, str] | None = None,
        removals: Iterable[str] = (),
        session_additions: Mapping[str, str] | None = None,
    ) -> dict[str, str]: ...
