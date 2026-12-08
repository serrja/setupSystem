"""Open a native account client in a foreground terminal on the local Wayland session."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

from setup_system_plugin_linux.posix.environment import session_environment
from setup_system_plugin_linux.posix.system_paths import protected

from setup_system.sdk.access import Permission
from setup_system.sdk.paths import user_paths
from setup_system.sdk.processes import ThreadIO

PERMISSION = Permission.NATIVE_TERMINAL.value
_FOOT = Path("/usr/bin/foot")


def available() -> bool:
    """Inspect the packaged terminal and local display without opening a window."""
    if os.geteuid() == 0:
        return False
    display = os.environ.get("WAYLAND_DISPLAY", "")
    root = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
    if not display or Path(display).name != display or not root.is_absolute():
        return False
    try:
        protected(_FOOT, directory=False)
        folder = root.lstat()
        endpoint = (root / display).lstat()
        return (
            os.access(_FOOT, os.X_OK)
            and _FOOT.is_file()
            and root.resolve() == root
            and stat.S_ISDIR(folder.st_mode)
            and folder.st_uid == os.getuid()
            and not folder.st_mode & 0o077
            and stat.S_ISSOCK(endpoint.st_mode)
            and endpoint.st_uid == os.getuid()
        )
    except (OSError, ValueError):
        return False


def run_native(io: ThreadIO, argv: list[str], *, cwd: Path | None = None) -> int:
    """Wait for the client. Its terminal owns all prompts, codes and secret input."""
    timeout = io.terminal_timeout
    if not available():
        raise ValueError(
            "A confirmed native terminal action and local Wayland session are required"
        )
    program = Path(argv[0]) if argv else Path()
    if not program.is_absolute() or not program.is_file() or not os.access(program, os.X_OK):
        raise ValueError("The selected native client is unavailable")
    if any("\x00" in argument for argument in argv):
        raise ValueError("Invalid native argument")
    if cwd is not None and (not cwd.is_absolute() or cwd.resolve() != cwd or not cwd.is_dir()):
        raise ValueError("The native working directory is unavailable")
    return io.command(
        [str(_FOOT), "--config=/dev/null", "--", *argv],
        cwd=user_paths().home if cwd is None else cwd,
        env=session_environment(()),
        stdin=subprocess.DEVNULL,
        private_stdout=True,
        timeout=timeout,
        check=False,
    ).returncode
