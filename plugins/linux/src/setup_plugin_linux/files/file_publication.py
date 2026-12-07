"""Publish owned files with pinned parent descriptors and verified same-filesystem staging."""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pydantic import Field

from setup_plugin_linux.files.user_storage import (
    checked_directory,
    safe_file,
)
from setup_plugin_linux.posix.atomic_rename import rename_new
from setup_system.sdk.paths import PathService
from setup_system.sdk.plugins import Inputs


class FileState(Inputs):
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    mode: int = Field(ge=0, le=0o777)
    uid: int = Field(ge=0)
    gid: int = Field(ge=0)


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def observe(path: Path) -> FileState | None:
    safe_file(path, os.getuid())
    if not path.exists():
        return None
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.getuid()
            or info.st_mode & 0o7022
        ):
            raise ValueError(f"Invalid managed file owner, links or permissions: {path}")
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    return FileState(
        sha256=checksum, mode=stat.S_IMODE(info.st_mode), uid=info.st_uid, gid=info.st_gid
    )


@contextmanager
def _directory_fd(directory: Path) -> Iterator[int]:
    """Pin each parent without following symlinks, including during a concurrent rename."""
    checked_directory(directory)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open("/", flags)
    try:
        home_depth = len(PathService().current_user().home.resolve().parts)
        for depth, name in enumerate(directory.parts[1:], start=2):
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            if depth >= home_depth and (info.st_uid != os.getuid() or info.st_mode & 0o022):
                raise ValueError(f"Unsafe parent during publication: {directory}")
        yield fd
    finally:
        os.close(fd)


def move_new(source: Path, destination: Path) -> None:
    """Move within one Linux filesystem only when the destination name is free."""
    with _directory_fd(source.parent) as source_fd, _directory_fd(destination.parent) as dest_fd:
        rename_new(source_fd, source.name, dest_fd, destination.name)
        os.fsync(source_fd)
        os.fsync(dest_fd)
