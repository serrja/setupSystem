"""Verified POSIX account identity shared with early source delivery."""

from __future__ import annotations

from pathlib import Path

from setup_system.sdk.plugins import Inputs


class TargetUser(Inputs):
    name: str
    uid: int
    gid: int
    home: Path
    shell: str
