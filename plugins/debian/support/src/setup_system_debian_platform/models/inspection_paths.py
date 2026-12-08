from __future__ import annotations

from pathlib import Path

from setup_system.sdk.plugins import ContractModel


class InspectionPaths(ContractModel):
    zoneinfo: Path = Path("/usr/share/zoneinfo")
    timezone: Path = Path("/etc/timezone")
    localtime: Path = Path("/etc/localtime")
