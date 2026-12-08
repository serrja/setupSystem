"""Start the package-owned native operation after checking its installed path."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import anyio
from setup_system_debian_platform.tool import verify_resource

from setup_system.bootstrap import run_native
from setup_system.sdk.processes import ThreadIO


def entry(io: ThreadIO) -> None:
    if os.geteuid() != 0:
        raise ValueError("This operation requires native administrative authorization.")
    verify_resource(
        io,
        Path("/usr/lib/setup-system/libexec/platform"),
        Path(__file__),
        "plugins/regional/setup_system_plugin_regional/adapters/entrypoint.py",
    )
    folder = Path(__file__).parent.parent
    spec = importlib.util.spec_from_file_location(
        "setup_system_plugin_regional",
        folder / "__init__.py",
        submodule_search_locations=[str(folder)],
    )
    if not spec or not spec.loader:
        raise ValueError("Installed regional implementation unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    from setup_system_plugin_regional.change import main

    main(io)


if __name__ == "__main__":
    anyio.run(run_native, entry)
