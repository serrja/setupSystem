from __future__ import annotations

from pathlib import Path

from setup_system_debian_platform.system_facts import FileMode

from setup_system.sdk.plugins import ContractModel


class DesktopFile(ContractModel):
    path: Path
    content: bytes
    mode: FileMode
    observed: str | None
    observed_mode: FileMode | None
