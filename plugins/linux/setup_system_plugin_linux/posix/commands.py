"""Run native command-line clients with their declared exit status semantics."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_linux.posix.environment import session_environment


def command(
    io: ThreadIO,
    *argv: str,
    capture: bool = False,
    accepted: tuple[int, ...] = (0,),
    private_stdout: bool = False,
) -> tuple[int, str]:
    """Read a bounded machine response and preserve failures from the native tool."""
    if not Path(argv[0]).is_absolute():
        raise ValueError("A native tool requires an absolute executable path")
    env = (
        session_environment(())
        if os.geteuid() != 0
        else {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"}
    )
    result = io.command(
        list(argv),
        timeout=20,
        check=False,
        env=env,
        stdin=subprocess.DEVNULL,
        stream_output=not capture,
        max_output_bytes=32768,
    )
    if result.returncode not in accepted:
        raise subprocess.CalledProcessError(
            result.returncode, result.args, None if private_stdout else result.stdout, result.stderr
        )
    return result.returncode, result.stdout or ""
