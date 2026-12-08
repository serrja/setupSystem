"""Publish reviewed user files using pinned Linux directory descriptors."""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Mapping
from pathlib import Path

from setup_system_plugin_linux.files.file_publication import FileState, observe
from setup_system_plugin_linux.files.user_storage import inside_home, private_directory, staged_file
from setup_system_plugin_linux.posix.atomic_rename import exchange, rename_new


def changed_files(
    desired: Mapping[Path, bytes],
    *,
    expected: Mapping[Path, FileState | None],
) -> tuple[Path, ...] | None:
    """Return changed paths, or None when all contents match."""
    changed = tuple(
        path
        for path, data in desired.items()
        if (previous := expected[path]) is None
        or observe(path) != previous
        or hashlib.sha256(data).hexdigest() != previous.sha256
    )
    return changed if changed else None


def state_at(parent: int, name: str) -> FileState | None:
    try:
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise ValueError(f"Unsafe file type, owner or link count for {name}")
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        after = os.fstat(descriptor)
        if after.st_ctime_ns != info.st_ctime_ns:
            raise ValueError(f"File changed while observing {name}")
        return FileState(
            sha256=checksum,
            uid=info.st_uid,
            gid=info.st_gid,
            mode=stat.S_IMODE(info.st_mode),
        )


def apply_files(
    desired: Mapping[Path, bytes],
    *,
    expected: Mapping[Path, FileState | str | None],
    modes: Mapping[Path, int] | None = None,
    directories: tuple[Path, ...] = (),
) -> None:
    """Recheck all reviewed files and atomically publish each replacement."""
    if os.geteuid() == 0:
        raise PermissionError("Run user file operations as the intended account")
    if set(expected) != set(desired):
        raise ValueError("The reviewed file set changed")
    current: dict[Path, FileState | None] = {}
    for path in desired:
        target = inside_home(path)
        state = observe(target)
        before = expected[path]
        observed = state.sha256 if isinstance(before, str) and state is not None else state
        if before != observed:
            raise ValueError(f"File changed since preview: {target}")
        current[target] = state
    for directory in directories:
        with private_directory(directory):
            continue
    for path, data in desired.items():
        before = current[inside_home(path)]
        mode = (modes or {}).get(path, 0o600 if before is None else before.mode)
        if before and before.sha256 == hashlib.sha256(data).hexdigest() and before.mode == mode:
            continue
        with private_directory(path.parent) as parent:
            if state_at(parent, path.name) != before:
                raise ValueError(f"File changed during publication: {path}")
            with staged_file(parent, path.name, data, mode) as stage:
                if before is None:
                    rename_new(parent, stage, parent, path.name)
                else:
                    candidate = state_at(parent, stage)
                    exchange(parent, stage, path.name)
                    try:
                        if state_at(parent, stage) != before:
                            raise ValueError(f"Concurrent edits during publication of {path}")
                    except (ValueError, OSError):
                        # Preserve the displaced inode even if its contents cannot be inspected.
                        # Move it out of the temporary name before that context cleans up.
                        conflict = stage + ".conflict"
                        try:
                            if candidate is not None and state_at(parent, path.name) == candidate:
                                exchange(parent, stage, path.name)
                            else:
                                rename_new(parent, stage, parent, conflict)
                        except (FileNotFoundError, PermissionError, ValueError):
                            rename_new(parent, stage, parent, conflict)
                        raise
                os.fsync(parent)
