"""Apply and verify a confirmed graphical login change."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path

from setup_system_debian_platform.system_facts import SystemSnapshot
from setup_system_plugin_linux.posix.account_identity import TargetUser
from setup_system_plugin_linux.posix.identity import validate_user_path

from setup_system.sdk.processes import ThreadIO

from .login_boot import manager_enabled
from .login_files import (
    DesktopPaths,
    LoginFiles,
)
from .login_plan import default_target, plan_login
from .models import DesktopPlan, LoginConsent

Runner = Callable[..., subprocess.CompletedProcess[str]]


def _require_root() -> None:
    if os.geteuid() != 0:
        raise PermissionError("Graphical login and boot configuration require root")


class DesktopSystem:
    """Apply a checked plan to protected configuration and service state."""

    def __init__(
        self,
        io: ThreadIO,
        root: Path,
        *,
        paths: DesktopPaths | None = None,
        owner_uid: int = 0,
    ) -> None:
        self.root = root
        self.io = io
        self.run: Runner = io.command
        self.paths = DesktopPaths() if paths is None else paths
        self.files = LoginFiles(self.paths, owner_uid)

    def _command(
        self, arguments: list[str], *, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        result = self.run(
            arguments,
            env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C", "LC_ALL": "C"},
            stream_output=arguments[-1] != "get-default",
            timeout=120,
            check=check,
        )
        if check and result.returncode:
            raise subprocess.CalledProcessError(
                result.returncode, arguments, result.stdout, result.stderr
            )
        return result

    def plan(
        self,
        target: TargetUser,
        environment: Mapping[str, str],
        *,
        snapshot: SystemSnapshot | None = None,
    ) -> DesktopPlan:
        return plan_login(
            self.io, self.root, self.files, self._command, target, environment, snapshot
        )

    def revalidate(
        self,
        confirmed: LoginConsent,
        target: TargetUser,
        environment: Mapping[str, str],
        *,
        snapshot: SystemSnapshot | None = None,
    ) -> DesktopPlan:
        """Check original consent and resolve root-only facts before the first write."""
        _require_root()
        fresh = self.plan(target, environment, snapshot=snapshot)
        confirmed.verify(fresh.consent)
        return fresh

    def apply(self, plan: DesktopPlan) -> bool:
        _require_root()
        if plan.consent.deferred:
            raise ValueError("Desktop plan needs a privileged revalidation before apply")
        already_enabled = manager_enabled(self.files)
        if (
            already_enabled != plan.consent.manager_enabled
            or default_target(self._command) != plan.previous_target
        ):
            raise ValueError("Display manager or boot target changed after planning")
        for item in plan.files:
            digest = self.files.fingerprint(item.path)
            current_mode = None if digest is None else stat.S_IMODE(item.path.lstat().st_mode)
            if (digest, current_mode) != (item.observed, item.observed_mode):
                raise ValueError("Managed desktop destination changed after planning")
        launcher = validate_user_path(
            Path(plan.environment["XDG_DATA_HOME"]) / "setup-system/bin/start-hyprland", plan.target
        )
        if not launcher.is_file():
            raise ValueError("The selected user session launcher is missing or unsafe")
        info = launcher.lstat()
        if (
            info.st_uid != plan.target.uid
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or not info.st_mode & stat.S_IXUSR
        ):
            raise ValueError("The selected user session launcher is missing or unsafe")
        changed = any(
            item.observed != hashlib.sha256(item.content).hexdigest()
            or stat.S_IMODE(item.path.stat().st_mode) != item.mode
            for item in plan.files
        )
        if not changed and already_enabled and plan.previous_target == "graphical.target":
            return False
        try:
            for item in plan.files:
                digest = self.files.fingerprint(item.path)
                current_mode = None if digest is None else stat.S_IMODE(item.path.lstat().st_mode)
                if (digest, current_mode) != (item.observed, item.observed_mode):
                    raise ValueError(f"Desktop file changed before publication: {item.path}")
                self.files.write(item.path, item.content, item.mode)
            if changed:
                self._command(
                    [
                        "/usr/bin/systemctl",
                        "--system",
                        "--no-pager",
                        "--no-ask-password",
                        "daemon-reload",
                    ]
                )
            if not manager_enabled(self.files):
                self._command(
                    [
                        "/usr/bin/systemctl",
                        "--system",
                        "--no-pager",
                        "--no-ask-password",
                        "enable",
                        "greetd.service",
                    ]
                )
            if default_target(self._command) != plan.previous_target:
                raise ValueError("System boot target changed after consent")
            if plan.previous_target != "graphical.target":
                self._command(
                    [
                        "/usr/bin/systemctl",
                        "--system",
                        "--no-pager",
                        "--no-ask-password",
                        "set-default",
                        "graphical.target",
                    ]
                )
            return True
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            raise RuntimeError(
                "The graphical login change stopped. Inspect the configuration before reboot."
            ) from error
