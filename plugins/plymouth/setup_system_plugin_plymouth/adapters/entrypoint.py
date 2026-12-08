"""Recheck the installed package before a privileged native operation."""

from __future__ import annotations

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
    if os.geteuid() != 0:
        raise ValueError("This operation requires native administrative authorization.")
    folder = Path(__file__).parent.parent
    verify_resource(
        io,
        Path("/usr/lib/setup-system/libexec/platform"),
        Path(__file__),
        "plugins/plymouth/setup_system_plugin_plymouth/adapters/entrypoint.py",
    )
    spec = importlib.util.spec_from_file_location(
        "setup_system_plugin_plymouth",
        folder / "__init__.py",
        submodule_search_locations=[str(folder)],
    )
    if not spec or not spec.loader:
        raise ValueError("Package-owned implementation unavailable.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    actions = importlib.import_module(spec.name + ".actions")
    models = importlib.import_module(spec.name + ".models")
    raw = sys.stdin.buffer.read(262145)
    if len(raw) > 262144:
        raise ValueError("Request exceeds the native bound.")
    actions.apply_boot(io, models.Confirmation.model_validate_json(raw))


if __name__ == "__main__":
    main()
