"""Locate runtime resources and verify the installed Debian program before become."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from setup_system.sdk.processes import ThreadIO

PACKAGE = "setup-system"
INSTALLED = Path("/usr/lib") / PACKAGE
RUNTIME_STATE = Path("/var/lib/setup-system")
NATIVE_PYTHON = RUNTIME_STATE / "python/bin/python"
NATIVE_BIN = RUNTIME_STATE / "python/bin"
GUIDES = Path("/usr/share/doc") / PACKAGE / "docs"


def resource_root() -> Path:
    return INSTALLED


def _query(io: ThreadIO, *args: str) -> str:
    try:
        return io.command(
            list(args),
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
            cwd="/",
            stdin=subprocess.DEVNULL,
            timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Could not verify the installed Debian package") from exc


def _package_paths(
    io: ThreadIO,
) -> set[Path]:
    status = _query(io, "/usr/bin/dpkg-query", "-W", "-f=${Status}", PACKAGE)
    if status not in {"install ok installed", "hold ok installed"}:
        raise ValueError("The Debian package must be configured")
    if _query(io, "/usr/bin/dpkg", "--verify", PACKAGE):
        raise ValueError("The Debian package failed its integrity check")
    return {Path(name) for name in _query(io, "/usr/bin/dpkg-query", "-L", PACKAGE).splitlines()}


def verify_installation(io: ThreadIO, root: Path) -> None:
    """Compare package-owned resources with dpkg inventory and permissions."""
    if root != INSTALLED:
        raise ValueError("System changes require the installed Debian package")
    owned = _package_paths(io)
    for tree in (root,):
        io.native_files.protected(tree)
        expected = {p for p in owned if p.is_relative_to(tree)}
        actual = {tree, *tree.rglob("*")}
        if tree not in expected or actual != expected:
            raise ValueError("Program resources differ from the Debian package inventory")
        for entry in actual:
            io.native_files.protected(entry, directory=entry.is_dir())
    for directory in (RUNTIME_STATE, RUNTIME_STATE / "python", NATIVE_BIN):
        io.native_files.protected(directory)
    source = (root / "runtime/source").read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{40}", source):
        raise ValueError("Invalid installed source identity")
    io.native_files.protected(NATIVE_BIN / "setup-system-native", directory=False)
    io.native_files.protected(NATIVE_BIN / "setup-system-platform", directory=False)
    if not NATIVE_PYTHON.is_file() or not os.access(NATIVE_PYTHON, os.X_OK):
        raise ValueError("The Debian application environment is incomplete")


def require_installed_resource(io: ThreadIO, source: Path, relative: str) -> None:
    """Check the identity and complete package before a fixed privileged helper runs."""
    if (
        source != INSTALLED / relative
        or not source.is_relative_to(INSTALLED)
        or ".." in source.parts
    ):
        raise ValueError("This helper requires the installed Debian package")
    verify_installation(io, INSTALLED)
    io.native_files.protected(source, directory=False)
    if not source.is_file():
        raise ValueError("The installed Debian helper is missing")


def verify_backend(io: ThreadIO, module_file: Path) -> None:
    if not module_file.is_absolute() or not module_file.is_relative_to(
        RUNTIME_STATE / "python/lib"
    ):
        raise ValueError("Expected a module from the package-owned environment")
    if module_file.resolve(strict=True) != module_file:
        raise ValueError("The backend module must be a protected regular file")
    io.native_files.protected(module_file, directory=False)
    verify_installation(io, INSTALLED)
