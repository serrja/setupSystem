from __future__ import annotations

from enum import StrEnum


class Mode(StrEnum):
    REMOVE = "remove"
    PURGE = "purge"
    AUTOREMOVE = "autoremove"
