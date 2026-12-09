"""Readback from an owned and verified user file."""

from __future__ import annotations

from setup_system.sdk.models.inputs import Inputs


class FileSnapshot(Inputs):
    data: bytes
    device: int
    inode: int
    mode: int
    group: int
    modified_ns: int
