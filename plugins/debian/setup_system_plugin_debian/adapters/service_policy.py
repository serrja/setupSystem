"""Temporarily defer package-triggered service starts under policy-rc.d."""

from __future__ import annotations

import contextlib
import os
import stat
import tempfile
from collections.abc import Iterator
from pathlib import Path

from setup_system.sdk.environment.native_files import NativeFiles
from setup_system.sdk.models.observed_file import ObservedFile

DEFER_POLICY = b"#!/bin/sh\n# setupSystem temporary package-stage policy\nexit 101\n"
ADMIN_POLICIES = {b"#!/bin/sh\nexit 101\n", b"#!/bin/sh\nexit 101"}


def _review(files: NativeFiles, path: Path) -> ObservedFile | None:
    before = files.observe(path)
    if before is not None and before.data != DEFER_POLICY:
        if before.data not in ADMIN_POLICIES:
            raise ValueError("Existing service policy needs review before safe package deferral")
        if not before.mode & stat.S_IXUSR:
            raise ValueError(
                "Existing service policy is not executable; review it before installation"
            )
    return before


def _release(files: NativeFiles, path: Path, approved: ObservedFile) -> None:
    area = Path(tempfile.mkdtemp(prefix=".setup-system-policy-", dir=path.parent))
    files.mode_new_directory(area, 0o700)
    claimed = area / "displaced"
    try:
        files.move_new(path, claimed)
        try:
            if files.observe(claimed) != approved:
                raise RuntimeError("Temporary service policy changed; review it before retrying")
        except BaseException:
            try:
                files.move_new(claimed, path)
            except FileExistsError as exc:
                raise RuntimeError(
                    f"Service policy changed concurrently; retained {claimed}"
                ) from exc
            raise
        claimed.unlink()
    finally:
        if not any(area.iterdir()):
            area.rmdir()


@contextlib.contextmanager
def defer_services(files: NativeFiles, path: Path) -> Iterator[None]:
    before = _review(files, path)
    if before is not None and before.data != DEFER_POLICY:
        yield
        return
    flags = os.O_NOFOLLOW | os.O_CLOEXEC
    if before is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | flags, 0o600)
    else:
        descriptor = os.open(path, os.O_RDONLY | flags)
    try:
        handle = os.fstat(descriptor)
        if before is None:
            if os.write(descriptor, DEFER_POLICY) != len(DEFER_POLICY):
                raise OSError("Could not write the complete temporary service policy")
        elif (handle.st_dev, handle.st_ino) != (before.device, before.inode) or os.pread(
            descriptor, len(DEFER_POLICY) + 1, 0
        ) != DEFER_POLICY:
            raise ValueError("Service policy changed during its review")
        os.fchmod(descriptor, 0o755)
        os.fsync(descriptor)
        approved = files.observe(path)
        if (
            approved is None
            or (approved.device, approved.inode) != (handle.st_dev, handle.st_ino)
            or approved.data != DEFER_POLICY
        ):
            raise ValueError("Service policy changed before package execution")
        try:
            yield
        finally:
            _release(files, path, approved)
    finally:
        os.close(descriptor)
