from __future__ import annotations

from enum import StrEnum


class FileResourceKind(StrEnum):
    EXECUTABLE = "executable"
    FILE = "file"
    DIRECTORY = "directory"
