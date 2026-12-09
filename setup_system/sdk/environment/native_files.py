"""Protected filesystem operations supplied by the selected native platform."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from setup_system.sdk.models.observed_file import ObservedFile


class NativeFiles(Protocol):
    def protected(self, path: Path, *, directory: bool = True) -> None: ...

    def observe(self, path: Path) -> ObservedFile | None: ...

    def mode_new_directory(self, path: Path, mode: int) -> None: ...

    def move_new(self, source: Path, destination: Path) -> None: ...

    def write(self, path: Path, data: bytes, mode: int, *, parent_mode: int = 0o700) -> None: ...
