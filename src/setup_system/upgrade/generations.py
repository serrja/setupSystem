"""Archive SDK 3 pointers without moving their sealed environments."""

import hashlib
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path

from setup_system_sdk.operations.files.generations import bounded_file, verify_generation

from setup_system.infrastructure.plugins.generation_store import GenerationPointer
from setup_system.infrastructure.plugins.storage_epoch import (
    BACKUP,
    INVENTORY_LIMIT,
    RECORD,
    backup_bytes,
    historical_workers,
    locked_evidence,
    verify_cutover,
)


def _record_once(path: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".cutover-") as candidate:
        candidate.write(data)
        candidate.flush()
        os.fsync(candidate.fileno())
        try:
            os.link(candidate.name, path, follow_symlinks=False)
        except FileExistsError:
            if bounded_file(path, INVENTORY_LIMIT) != data:
                raise ValueError(
                    f"Restore the original worker cutover evidence at {path}."
                ) from None
        fd = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def archive_workers() -> Path | None:
    root = historical_workers()
    with locked_evidence(root) as evidence:
        if os.path.lexists(root.with_name(RECORD)):
            verify_cutover(root, evidence)
            return root.with_name(BACKUP)
        if not evidence:
            if os.path.lexists(root.with_name(BACKUP)):
                raise ValueError("Restore retained workers before completing their cutover.")
            return None
        seals = set()
        pointers: dict[Path, str] = {}
        current: dict[str, list[str]] = defaultdict(list)
        for key, data in evidence.items():
            member = Path(key)
            if member.name == "generation.sha256":
                directory = root / member.parent
                verify_generation(directory)
                manifest = json.loads(bounded_file(directory / "manifest.json", 4 * 1024 * 1024))
                if manifest.get("id") != member.parts[0]:
                    raise ValueError(f"Retained worker manifest identity differs at {directory}")
                seals.add(member.parent)
                continue
            pointer = GenerationPointer.model_validate_json(data)
            if pointer.plugin_id != member.parent.name:
                raise ValueError(f"Retained pointer identity differs at {root / member}")
            if member.name in {"active.json", "disabled.json"}:
                current[pointer.plugin_id].append(member.name)
            elif member.stem != pointer.generation:
                raise ValueError(f"Retained pointer generation differs at {root / member}")
            identity = member.parent / pointer.generation
            if pointers.setdefault(identity, pointer.digest) != pointer.digest:
                raise ValueError(f"Conflicting release digests for {root / identity}")
        if any(len(names) != 1 for names in current.values()) or seals != pointers.keys():
            raise ValueError(f"Resolve orphaned or conflicting retained worker evidence at {root}")
        data = backup_bytes(root, evidence)
        if len(data) > INVENTORY_LIMIT:
            raise ValueError("Retained worker backup exceeds its evidence bound")
        _record_once(root.with_name(BACKUP), data)
        return root.with_name(BACKUP)


def finish_cutover(saved: Path) -> None:
    root = historical_workers()
    with locked_evidence(root) as evidence:
        data = bounded_file(saved, INVENTORY_LIMIT)
        if data != backup_bytes(root, evidence):
            raise ValueError("Historical worker evidence changed during migration")
        _record_once(root.with_name(RECORD), hashlib.sha256(data).hexdigest().encode())
        verify_cutover(root, evidence)
