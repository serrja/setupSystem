"""Durable ownership of a tool environment before its first installed file."""

from __future__ import annotations

import argparse
import os
from enum import StrEnum
from pathlib import Path
from uuid import UUID, uuid4

from platformdirs import user_data_path
from setup_system_sdk.contracts.common import Identifier, Inputs
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.operations import Executor
from setup_system_sdk.operations.files import retirement_checkpoint as retirement
from setup_system_sdk.operations.files.file_publication import move_new
from setup_system_sdk.operations.files.user_storage import (
    FileSnapshot,
    checked_directory,
    inside_home,
    private_directory,
    publish_revision,
)


class CreationPhase(StrEnum):
    PREPARED = "prepared"
    BUILDING = "building"
    SEALED = "sealed"
    PUBLISHING = "publishing"
    ACTIVE = "active"
    ABORTED = "aborted"


class Creation(Inputs):
    plugin_id: Identifier
    operation_id: UUID
    executor: Executor
    source: Digest
    attempt: UUID
    device: int
    inode: int
    phase: CreationPhase


def _journal(folder: Path) -> Path:
    return inside_home(folder.parent / ".creation" / (folder.name + ".json"))


def load(folder: Path) -> Creation | None:
    journal = _journal(folder)
    if not os.path.lexists(journal):
        return None
    with private_directory(journal.parent, create=False) as directory:
        data = FileSnapshot.read(directory, journal.name).data
    record = Creation.model_validate_json(data)
    if (
        record.plugin_id != folder.parent.name
        or record.executor.plugin_id != record.plugin_id
        or record.source != folder.name
    ):
        raise ValueError("Pending generation belongs to a different executor or source")
    return record


def save(folder: Path, record: Creation, previous: Creation | None) -> Creation:
    journal = _journal(folder)
    with private_directory(journal.parent) as directory:
        observed = FileSnapshot.read(directory, journal.name) if previous else None
        if observed and Creation.model_validate_json(observed.data) != previous:
            raise ValueError("Pending generation changed during recovery")
        backup = (
            f"{journal.name}.{previous.attempt}.{previous.phase}.{uuid4().hex}"
            if previous
            else None
        )
        publish_revision(
            directory,
            journal.name,
            observed,
            directory,
            journal.name,
            record.model_dump_json().encode(),
            backup,
        )
    return record


def transition(folder: Path, record: Creation, phase: CreationPhase) -> Creation:
    return save(folder, record.model_copy(update={"phase": phase}), record)


def _attempt(folder: Path, attempt: UUID) -> Path:
    return _journal(folder).parent / str(attempt)


def begin(folder: Path, operation: UUID, executor: Executor) -> Creation:
    previous = load(folder)
    if previous and previous.phase not in {CreationPhase.ABORTED, CreationPhase.ACTIVE}:
        raise ValueError(f"Recover pending tool generation of operation {previous.operation_id}")
    if os.path.lexists(folder):
        raise ValueError("A directory already occupies the confirmed generation path")
    attempt = uuid4()
    staging = _attempt(folder, attempt)
    with private_directory(staging) as directory:
        os.mkdir("empty", 0o700, dir_fd=directory)
        info = os.stat("empty", dir_fd=directory, follow_symlinks=False)
        os.fsync(directory)
    record = Creation(
        plugin_id=executor.plugin_id,
        executor=executor,
        operation_id=operation,
        source=folder.name,
        attempt=attempt,
        device=info.st_dev,
        inode=info.st_ino,
        phase=CreationPhase.PREPARED,
    )
    save(folder, record, previous)
    # Only this empty directory is moved. The venv is built at its final absolute path.
    move_new(staging / "empty", folder)
    return transition(folder, record, CreationPhase.BUILDING)


def preserve_unpublished(folder: Path, record: Creation) -> Creation:
    if load(folder) != record:
        raise ValueError("The pending generation changed")
    if record.phase is CreationPhase.ABORTED:
        return record
    if record.phase not in {CreationPhase.PREPARED, CreationPhase.BUILDING, CreationPhase.SEALED}:
        raise ValueError("Publication may have started. Inspect the wrapper journal before repair")
    active = folder.parent / "active"
    if active.exists() and active.read_bytes() == (record.source + "\n").encode():
        raise ValueError("The active tool environment cannot be retired as a failed build")
    staging = _attempt(folder, record.attempt)
    retained = staging / "unpublished"
    candidates = [p for p in (folder, staging / "empty", retained) if os.path.lexists(p)]
    if len(candidates) != 1:
        raise ValueError("Generation ownership is ambiguous. Preserve the directory for inspection")
    path = checked_directory(candidates[0])
    info = path.lstat()
    if (info.st_dev, info.st_ino, info.st_uid) != (record.device, record.inode, os.getuid()):
        raise ValueError("The pending directory was replaced. The replacement was preserved")
    if path != retained:
        move_new(path, retained)
        if not os.path.samestat(retained.lstat(), info):
            raise ValueError(f"A racing directory was retained at {retained}")
    return transition(folder, record, CreationPhase.ABORTED)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Retain an interrupted unpublished Python tool generation for recovery."
    )
    parser.add_argument("source", help="Source SHA-256 displayed by the failed configuration")
    parser.add_argument("operation", type=UUID)
    parser.add_argument(
        "--retain",
        action="store_true",
        help="Move only the recorded unpublished directory to its private recovery area.",
    )
    args = parser.parse_args()
    import re

    if (
        os.getuid() == 0
        or os.getuid() != os.geteuid()
        or not re.fullmatch("[a-f0-9]{64}", args.source)
    ):
        parser.error("Run as the owning user and supply the exact generation digest")
    folder = inside_home(user_data_path("setup-system") / "toolchains/python" / args.source)
    with retirement.allow_creation(folder):
        record = load(folder)
        if record is None or record.operation_id != args.operation:
            parser.error("The pending generation does not match that operation")
        print(record.model_dump_json())
        if args.retain:
            print(preserve_unpublished(folder, record).model_dump_json())


if __name__ == "__main__":
    main()
