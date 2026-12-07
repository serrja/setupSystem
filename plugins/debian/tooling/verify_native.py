"""Inspect the offline Debian archive without running maintainer scripts."""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import tempfile
import tomllib
from pathlib import Path
from zipfile import ZipFile


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(archive: Path) -> None:
    version = subprocess.check_output(
        ["dpkg-deb", "-f", str(archive), "Version"], text=True
    ).strip()
    with tempfile.TemporaryDirectory() as stage:
        root = Path(stage)
        subprocess.run(["dpkg-deb", "--extract", str(archive), str(root)], check=True)
        runtime = root / "usr/lib/setup-system"
        assets = runtime / "runtime"
        source = (assets / "source").read_text().strip()
        if not re.fullmatch(r"[a-f0-9]{40}", source):
            raise ValueError("Invalid package source identity")
        policy = tomllib.loads((runtime / "executors.toml").read_text())
        if not policy.get("handlers") or not (runtime / "libexec/execute").is_file():
            raise ValueError("Missing protected system action policy")
        if any((runtime / "plugins").rglob("manifest.json")):
            raise ValueError("A legacy plugin manifest was packaged")
        for arch in ("amd64", "arm64"):
            uv = assets / "uv" / arch / "uv"
            if (uv.parent / "uv.sha256").read_text() != f"{sha(uv)}  uv\n":
                raise ValueError("Incorrect bundled uv checksum")
            folder = assets / "wheelhouse" / arch
            wheels = list(folder.glob("*.whl"))
            requirements = (assets / f"environment-{arch}.txt").read_text().splitlines()
            hashes = {line.partition(" --hash=sha256:")[2] for line in requirements}
            if hashes != {sha(path) for path in wheels} or len(requirements) != len(wheels):
                raise ValueError("Offline package hashes differ from the wheel inventory")
            missing = [
                name
                for name in (
                    "setup-system",
                    "setup-system-plugin-linux",
                    "setup-system-plugin-debian",
                )
                if not any(row.startswith(name + "==") for row in requirements)
            ]
            if missing:
                raise ValueError(
                    "Missing bundled host/provider distributions: " + ", ".join(missing)
                )
            with ZipFile(folder / f"setup_system-{version}-py3-none-any.whl") as wheel:
                if not {
                    "setup_system/sdk/__init__.py",
                    "setup_system/ui/app.tcss",
                } <= set(wheel.namelist()):
                    raise ValueError("Host wheel is missing SDK or Textual styling")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    verify(parser.parse_args().archive)
