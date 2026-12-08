from __future__ import annotations

import hashlib

from setup_system.sdk.plugins import Inputs


class ObservedFile(Inputs):
    data: bytes
    device: int
    inode: int
    uid: int
    gid: int
    mode: int
    access_acl: bytes | None

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.data).hexdigest()
