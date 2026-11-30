"""Run native command-line clients with their declared exit status semantics."""

import os
import subprocess
from pathlib import Path

from setup_system_sdk.adapters.posix.environment import session_environment
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO


def command(
    io: WorkerThreadIO,
    *argv: str,
    capture: bool = False,
    accepted: tuple[int, ...] = (0,),
    private_stdout: bool = False,
) -> tuple[int, str]:
    """Read a bounded machine response and preserve failures from the native tool."""
    if not Path(argv[0]).is_absolute():
        raise ValueError("A native tool requires an absolute executable path")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "LC_ALL": "C.UTF-8"}
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
        if name in os.environ:
            env[name] = os.environ[name]
    if os.geteuid() != 0:
        env.update(session_environment(io.processes.session_fields))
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
