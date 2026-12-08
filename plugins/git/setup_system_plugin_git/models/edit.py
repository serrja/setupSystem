from __future__ import annotations

import hashlib
from pathlib import Path

from setup_system_plugin_linux.files.file_publication import FileState

from setup_system.sdk.plugins import FileResourceKind, Inputs, Resource, ResourceOwnership


class Edit(Inputs):
    path: Path
    state: FileState | None
    content: bytes

    def resource(self) -> Resource:
        return Resource(
            kind=FileResourceKind.FILE,
            identity=str(self.path),
            ownership=ResourceOwnership.CREATED
            if self.state is None
            else ResourceOwnership.MODIFIED,
            before=self.state.sha256 if self.state else None,
            before_permissions=self.state.mode if self.state else None,
            after=hashlib.sha256(self.content).hexdigest(),
            cleanup=self.state is None,
            permissions=self.state.mode if self.state else 0o600,
        )
