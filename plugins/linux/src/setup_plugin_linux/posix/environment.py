"""Verify current Linux account and session sockets for native clients."""

from __future__ import annotations

import os
import pwd
import stat
from pathlib import Path

from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.paths import PathService


def session_environment(fields: tuple[str, ...]) -> dict[str, str]:
    snapshot = EnvironmentService.snapshot_current()
    user_paths, _ = PathService().resolve_current(snapshot)
    uid = os.getuid()
    account = pwd.getpwuid(uid)
    if user_paths.home.resolve() != Path(account.pw_dir).resolve():
        raise PermissionError("The session environment does not match the invoking user")
    environment = EnvironmentService(snapshot, user_paths).for_process(
        overrides={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
        removals=(
            *(
                key
                for key in snapshot
                if key
                not in {
                    "HOME",
                    "XDG_CONFIG_HOME",
                    "XDG_DATA_HOME",
                    "XDG_CACHE_HOME",
                    "XDG_STATE_HOME",
                    "XDG_RUNTIME_DIR",
                    "DBUS_SESSION_BUS_ADDRESS",
                    "USERPROFILE",
                    "PATH",
                    "LC_ALL",
                    "LANG",
                    "DISPLAY",
                    "WAYLAND_DISPLAY",
                    *fields,
                }
            ),
        ),
    )
    runtime = Path(snapshot.get("XDG_RUNTIME_DIR") or f"/run/user/{uid}")
    bus = runtime / "bus"
    address = f"unix:path={bus}"
    try:
        folder = runtime.lstat()
        if (
            runtime.is_absolute()
            and runtime.resolve() == runtime
            and folder.st_uid == uid
            and stat.S_ISDIR(folder.st_mode)
            and stat.S_IMODE(folder.st_mode) == 0o700
        ):
            environment["XDG_RUNTIME_DIR"] = str(runtime)
            if snapshot.get("DBUS_SESSION_BUS_ADDRESS", address) == address and _user_socket(
                bus, uid
            ):
                environment["DBUS_SESSION_BUS_ADDRESS"] = address
            display = environment.get("WAYLAND_DISPLAY")
            if display is not None and (
                Path(display).name != display or not _user_socket(runtime / display, uid)
            ):
                environment.pop("WAYLAND_DISPLAY", None)
    except OSError:
        pass
    if "XDG_RUNTIME_DIR" not in environment:
        environment.pop("WAYLAND_DISPLAY", None)
    return environment


def _user_socket(path: Path, uid: int) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    return path.is_absolute() and stat.S_ISSOCK(info.st_mode) and info.st_uid == uid


def ssh_socket() -> dict[str, str]:
    name = EnvironmentService.snapshot_current().get("SSH_AUTH_SOCK")
    return {"SSH_AUTH_SOCK": name} if name and _user_socket(Path(name), os.getuid()) else {}
