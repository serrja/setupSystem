"""Protect and verify the boot files published by Plymouth actions."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import tempfile
from pathlib import Path

from setup_system_plugin_linux.posix.system_paths import protected


def digest(path: Path) -> str | None:
    protected(path, directory=False)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"Unsupported boot file: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_verified(source: Path, destination: Path, mode: int, *, before: str | None = None) -> None:
    protected(destination, directory=False)
    expected = digest(source)
    if expected is None:
        raise ValueError("Missing boot file to copy")
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        shutil.copyfile(source, temporary)
        temporary.chmod(mode)
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        if digest(temporary) != expected:
            raise RuntimeError("Boot file copy verification failed")
        if digest(destination) != before:
            raise ValueError(f"Boot destination changed during preparation: {destination}")
        os.replace(temporary, destination)
        directory = os.open(destination.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def backup_files(destination: Path, paths: tuple[Path, ...]) -> None:
    """Preserve administrator-readable copies under their filesystem paths."""
    for path in paths:
        before = digest(path)
        if before is None:
            continue
        target = destination / path.relative_to("/")
        target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        copy_verified(path, target, 0o600)
        if digest(target) != before or digest(path) != before:
            raise ValueError(f"Boot file changed while saving a copy: {path}")
