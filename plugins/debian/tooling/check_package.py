"""Inspect the offline package and install its wheelhouse in a temporary environment."""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

from plugins.debian.tooling.verify_native import verify


def check(archive: Path) -> None:
    verify(archive)
    if sys.version_info[:2] != (3, 13):
        raise ValueError("The Debian application environment requires Python 3.13")
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
    if arch is None:
        raise ValueError("Unsupported wheelhouse architecture")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        subprocess.run(["dpkg-deb", "--extract", str(archive), str(root)], check=True)
        assets = root / "usr/lib/setup-system/runtime"
        uv = assets / "uv" / arch / "uv"
        environment = root / "python"
        home = root / "home"
        home.mkdir()
        env = {"HOME": str(home), "PATH": os.defpath, "LC_ALL": "C.UTF-8"}
        subprocess.run(
            [
                str(uv),
                "--offline",
                "--no-config",
                "venv",
                "--python",
                sys.executable,
                str(environment),
            ],
            cwd=root,
            env=env,
            check=True,
        )
        python = environment / "bin/python"
        subprocess.run(
            [
                str(uv),
                "--offline",
                "--no-config",
                "pip",
                "sync",
                "--python",
                str(python),
                "--only-binary=:all:",
                "--no-index",
                "--require-hashes",
                "--find-links",
                str(assets / "wheelhouse" / arch),
                str(assets / f"environment-{arch}.txt"),
            ],
            cwd=root,
            env=env,
            check=True,
        )
        subprocess.run(
            [python, "-I", "-B", "-m", "setup_system", "--version"], cwd=root, env=env, check=True
        )
        subprocess.run(
            [
                python,
                "-I",
                "-B",
                "-c",
                "from setup_system.runtime import Registry; r=Registry({}); "
                "assert len(r.installed) >= 2 and not any(p.error for p in r.installed.values()), "
                "[(p.candidate.plugin_id, p.error) for p in r.installed.values() if p.error]",
            ],
            cwd=root,
            env=env,
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    check(parser.parse_args().archive.resolve())
