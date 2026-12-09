from __future__ import annotations

from pathlib import Path

from setup_system.sdk.plugins import Inputs


class DesktopPaths(Inputs):
    boundary: Path = Path("/")
    config: Path = Path("/etc/greetd/setup-system.toml")
    unit_dropin: Path = Path("/etc/systemd/system/greetd.service.d/50-setup-system.conf")
    local_unit: Path = Path("/etc/systemd/system/greetd.service")
    vendor_unit: Path = Path("/usr/lib/systemd/system/greetd.service")
    display_manager: Path = Path("/etc/systemd/system/display-manager.service")
    registry: Path = Path("/etc/setup-system/login-users")
