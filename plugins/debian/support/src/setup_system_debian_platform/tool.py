"""Call an installed, protected resource helper with bounded JSON arguments."""

from __future__ import annotations

import subprocess
from pathlib import Path

from pydantic import JsonValue, TypeAdapter

from setup_system.sdk.processes import ThreadIO


def query(io: ThreadIO, tool: Path, operation: str, *parameters: str) -> JsonValue:
    io.native_files.protected(tool, directory=False)
    result = io.command(
        [str(tool), operation, *parameters],
        cwd="/",
        env={
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C.UTF-8",
            "SETUP_SYSTEM_ENV_FILE": "/etc/setup-system/runtime.env",
        },
        stdin=subprocess.DEVNULL,
        max_output_bytes=262144,
        timeout=60,
    )
    return TypeAdapter(JsonValue).validate_json(result.stdout)
