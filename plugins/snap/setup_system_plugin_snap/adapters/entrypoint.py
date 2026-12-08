"""Execute the verified package-owned Snap command at the native privilege boundary."""

from __future__ import annotations

import importlib
import importlib.util
import os
import sys
from pathlib import Path

import anyio
from setup_system_debian_platform.tool import verify_resource

from setup_system.bootstrap import run_native
from setup_system.sdk.processes import ThreadIO


def main() -> None:
    anyio.run(run_native, lambda io: _main(io))


def _main(
    io: ThreadIO,
) -> None:
    path = Path(__file__)
    verify_resource(
        io,
        Path("/usr/lib/setup-system/libexec/platform"),
        path,
        "plugins/snap/setup_system_plugin_snap/adapters/entrypoint.py",
    )
    if os.geteuid() != 0:
        raise ValueError("An authenticated administrator is required")
    spec = importlib.util.spec_from_file_location(
        "setup_system_plugin_snap",
        path.parent.parent / "__init__.py",
        submodule_search_locations=[str(path.parent.parent)],
    )
    if spec is None or spec.loader is None:
        raise ValueError("The installed Snap package is incomplete")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    from setup_system_plugin_snap.integration_actions import ApprovedChange, apply

    data = sys.stdin.buffer.read(65537)
    if len(data) > 65536:
        raise ValueError("The Snap approval exceeds its bound")
    anyio.from_thread.run(apply, io, ApprovedChange.model_validate_json(data).approval)


if __name__ == "__main__":
    main()
