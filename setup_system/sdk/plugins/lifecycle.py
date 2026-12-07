from __future__ import annotations

from enum import StrEnum


class LifecycleAction(StrEnum):
    CHECK = "check"
    INSTALL = "install"
    UPDATE = "update"
    CONFIGURE = "configure"
    UNINSTALL = "uninstall"
