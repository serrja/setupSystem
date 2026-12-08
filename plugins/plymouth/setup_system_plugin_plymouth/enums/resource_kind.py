from __future__ import annotations

from enum import StrEnum


class ResourceKind(StrEnum):
    BOOT = "boot"
    BOOT_FILE = "boot-file"
    BOOT_BACKUP = "boot-backup"
