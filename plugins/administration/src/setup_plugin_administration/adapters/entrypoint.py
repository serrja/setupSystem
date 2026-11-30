"""Start the package-owned native operation after checking its installed path."""

import os
from pathlib import Path

import anyio
from setup_system_debian_platform.tool import verify_resource
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO, native_call


def entry(io: WorkerThreadIO) -> None:
    if os.geteuid() != 0:
        raise ValueError("This operation requires native administrative authorization.")
    verify_resource(
        io,
        Path("/usr/lib/setup-system/libexec/platform"),
        Path(__file__),
        "plugins/administration/setup_plugin_administration/adapters/entrypoint.py",
    )


if __name__ == "__main__":
    anyio.run(native_call, entry)
    from setup_plugin_administration.grant import main

    main()
