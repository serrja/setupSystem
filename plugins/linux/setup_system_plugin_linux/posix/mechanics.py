"""Compose the protected file and process mechanisms on Linux."""

from __future__ import annotations

from pathlib import Path

from setup_system.sdk.models.observed_file import ObservedFile
from setup_system_plugin_linux.authorization import NativeProcess
from setup_system_plugin_linux.files.system_files import (
    set_new_directory_mode,
    validate_system_path,
    write_system,
)
from setup_system_plugin_linux.files.system_publication import observe_file
from setup_system_plugin_linux.posix.atomic_rename import move_new
from setup_system_plugin_linux.posix.system_paths import protected


def _check_system_directory(path: Path) -> None:
    validate_system_path(path, is_directory=True)


class LinuxFiles:
    def protected(self, path: Path, *, directory: bool = True) -> None:
        protected(path, directory=directory)

    def observe(self, path: Path) -> ObservedFile | None:
        return observe_file(path)

    def mode_new_directory(self, path: Path, mode: int) -> None:
        set_new_directory_mode(path, mode)

    def move_new(self, source: Path, destination: Path) -> None:
        move_new(source, destination, check_directory=_check_system_directory)

    def write(self, path: Path, data: bytes, mode: int, *, parent_mode: int = 0o700) -> None:
        write_system(path, data, mode, parent_mode=parent_mode)


class LinuxMechanics:
    def __init__(self) -> None:
        self.files = LinuxFiles()
        self.process = NativeProcess()
