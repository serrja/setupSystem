"""Recover interrupted host-owned generation creation under the plugin operation lock."""

import fcntl
import hashlib
import os
import shutil
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from setup_system_sdk.adapters.posix.atomic_rename import rename_new
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.operations.files import retirement_checkpoint as checkpoint
from setup_system_sdk.operations.files.generations import (
    bounded_file,
    generation_lock,
    private_storage,
)

from setup_system.infrastructure.plugins.generation_store import GenerationPointer, read_generation

PENDING = ".activating.json"
ALLOCATIONS = ".generation-allocations"


class Creation(Inputs):
    pointer: GenerationPointer
    previous: Digest | None
    owner: int
    root: tuple[int, int]
    directory: tuple[int, int]


@contextmanager
def directory_fd(path: Path) -> Iterator[int]:
    private_storage(path)
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        yield fd
    finally:
        os.close(fd)


def identity(path: Path) -> tuple[int, int]:
    private_storage(path)
    state = path.lstat()
    return state.st_dev, state.st_ino


def active_bytes(root: Path) -> bytes | None:
    try:
        return bounded_file(root / "active.json", 4096)
    except FileNotFoundError:
        return None


def digest(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def move_directory(source: Path, target: Path) -> None:
    with directory_fd(source.parent) as src, directory_fd(target.parent) as dest:
        rename_new(src, source.name, dest, target.name)
        os.fsync(src)
        os.fsync(dest)


def reservation(root: Path) -> Path:
    return root.parent / ALLOCATIONS / root.name


def begin_creation(root: Path, pointer: GenerationPointer, previous: bytes | None) -> None:
    # Only an empty allocation is moved. No environment bytes are written before the
    # durable record binds its directory inode to the final path and approved source.
    scratch = reservation(root)
    private_storage(scratch.parent, create=True)
    private_storage(scratch, create=True)
    if any(scratch.iterdir()) or os.path.lexists(root / pointer.generation):
        raise ValueError(
            f"Generation allocation for {root.name} is occupied. Preserve its contents."
        )
    with directory_fd(scratch.parent) as parent:
        os.fsync(parent)
    record = Creation(
        pointer=pointer,
        previous=digest(previous),
        owner=os.getuid(),
        root=identity(root),
        directory=identity(scratch),
    )
    checkpoint.publish(root, PENDING, record.model_dump_json().encode(), root.parent)
    move_directory(scratch, root / pointer.generation)


def pending_creation(root: Path) -> Creation | None:
    path = root / PENDING
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or info.st_nlink != 1
    ):
        raise ValueError("Unsafe plugin generation creation record")
    original = bounded_file(path, 4096)
    if not os.path.samestat(info, path.lstat()):
        raise ValueError("Generation creation record changed while reading it")
    record = Creation.model_validate_json(original)
    if (
        record.owner != os.getuid()
        or record.root != identity(root)
        or record.pointer.plugin_id != root.name
    ):
        raise ValueError("Generation creation record does not belong to this plugin directory")
    return record


def interrupted_creation(root: Path) -> Creation | None:
    if not os.path.lexists(root / PENDING):
        return None
    with directory_fd(root) as lease:
        try:
            fcntl.flock(lease, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return None
        return pending_creation(root)


def staged_pointer(root: Path, pointer: GenerationPointer) -> Path:
    return reservation(root).with_name(pointer.generation + ".pointer")


def replace_active(root: Path, pointer: GenerationPointer) -> None:
    # Stage outside the plugin tree so a process exit cannot strand an anonymous
    # file in a sealed generation or make the plugin's removal plan unreadable.
    staged = staged_pointer(root, pointer)
    checkpoint.publish(staged.parent, staged.name, pointer.model_dump_json().encode(), root.parent)
    with directory_fd(staged.parent) as source, directory_fd(root) as destination:
        os.replace(staged.name, "active.json", src_dir_fd=source, dst_dir_fd=destination)
        os.fsync(destination)
        os.fsync(source)


def clear_record(root: Path, record: Creation) -> None:
    if pending_creation(root) != record:
        raise ValueError("Generation creation record changed during recovery")
    staged = staged_pointer(root, record.pointer)
    try:
        candidate = bounded_file(staged, 4096)
    except FileNotFoundError:
        pass
    else:
        if candidate != record.pointer.model_dump_json().encode():
            raise ValueError("Pending publication contains a different generation pointer")
        with directory_fd(staged.parent) as staging:
            os.unlink(staged.name, dir_fd=staging)
            os.fsync(staging)
    with directory_fd(root) as fd:
        os.unlink(PENDING, dir_fd=fd)
        os.fsync(fd)


def reconcile_creation(root: Path, approved: str, *, published: bool = False) -> None:
    record = pending_creation(root)
    if record is None:
        if published:
            raise ValueError("Missing generation receipt after publication")
        return
    pointer = record.pointer
    target = root / pointer.generation
    scratch = reservation(root)
    active = active_bytes(root)
    protected = [active]
    for name in ("disabled.json", pointer.generation + ".json"):
        try:
            protected.append(bounded_file(root / name, 4096))
        except FileNotFoundError:
            pass
    for data in protected:
        if data is None:
            continue
        reference = GenerationPointer.model_validate_json(data)
        if reference.generation != pointer.generation:
            continue
        if reference != pointer or identity(target) != record.directory:
            raise ValueError("A retained generation conflicts with its creation receipt")
        read_generation(root, reference)
        clear_record(root, record)
        return
    if published or digest(active) != record.previous:
        raise ValueError("Active pointer differs from both sides of the pending publication")
    if approved != pointer.digest:
        raise ValueError(
            f"Retry activation of {root.name} with reviewed descriptor SHA-256 {pointer.digest} "
            f"to recover its unpublished generation {pointer.generation}."
        )
    if os.path.lexists(target):
        if identity(target) != record.directory:
            raise ValueError(f"Unpublished generation {pointer.generation} has a different inode")
        with generation_lock(target, exclusive=True):
            move_directory(target, scratch)
            if identity(scratch) != record.directory:
                move_directory(scratch, target)
                raise ValueError("Generation directory changed during recovery")
    if os.path.lexists(scratch):
        if identity(scratch) != record.directory:
            raise ValueError("Staged directory differs from the recorded generation inode")
        with generation_lock(scratch, exclusive=True), directory_fd(scratch.parent) as parent:
            shutil.rmtree(scratch.name, dir_fd=parent)
            os.fsync(parent)
    clear_record(root, record)
