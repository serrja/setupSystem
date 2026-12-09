"""Types of native capabilities supplied by a trusted platform entry point."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from setup_system.sdk.environment.native_files import NativeFiles
from setup_system.sdk.processes.thread import NativeProcess


class NativeMechanics(Protocol):
    @property
    def files(self) -> NativeFiles: ...

    @property
    def process(self) -> NativeProcess: ...


type NativeMechanicsFactory = Callable[[], NativeMechanics]
