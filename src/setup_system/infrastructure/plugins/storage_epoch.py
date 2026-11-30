"""Keep the current worker store isolated from immutable earlier environments."""

import hashlib
import json
import os
import re
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from platformdirs import user_data_path
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import FailureReport, OperationError
from setup_system_sdk.operations.files.generations import (
    bounded_file,
    generation_lock,
    private_storage,
)
from setup_system_sdk.operations.files.retirement_checkpoint import NAMESPACE

BACKUP = "sdk3-worker-pointers.backup.json"
RECORD = "sdk4-worker-cutover.sha256"
INVENTORY_LIMIT = 16 * 1024 * 1024
GENERATION = re.compile("[0-9a-f]{32}")


def historical_workers() -> Path:
    return user_data_path("setup-system") / "v10" / "extensions"


def current_workers() -> Path:
    return historical_workers().with_name("extensions-v4")


@contextmanager
def locked_evidence(root: Path) -> Iterator[dict[str, bytes]]:
    """Capture pointer and seal bytes without loading an old manifest or interpreter."""
    evidence: dict[str, bytes] = {}
    if not os.path.lexists(root):
        yield evidence
        return
    private_storage(root)
    size = 0
    with ExitStack() as leases:
        leases.enter_context(generation_lock(root, exclusive=False))
        for plugin in sorted(root.iterdir()):
            private_storage(plugin)
            if plugin.name == NAMESPACE:
                if any(plugin.iterdir()):
                    raise ValueError(f"Finish the retained worker retirement under {plugin}.")
                continue
            if not re.fullmatch("[a-z][a-z0-9_-]{0,63}", plugin.name):
                raise ValueError(f"Unrecognized retained worker directory {plugin}.")
            leases.enter_context(generation_lock(plugin, exclusive=False))
            for entry in sorted(plugin.iterdir()):
                if GENERATION.fullmatch(entry.name):
                    private_storage(entry)
                    leases.enter_context(generation_lock(entry, exclusive=False))
                    member, limit = entry / "generation.sha256", 128
                elif entry.name in {"active.json", "disabled.json"} or (
                    entry.suffix == ".json" and GENERATION.fullmatch(entry.stem)
                ):
                    member, limit = entry, 4096
                else:
                    raise ValueError(f"Retained worker entry requires explicit recovery: {entry}")
                name = member.relative_to(root).as_posix()
                try:
                    data = bounded_file(member, limit)
                except OSError as error:
                    raise ValueError(
                        f"Restore the retained worker evidence at {member}."
                    ) from error
                size += 2 * len(data) + len(name) + 16
                if size > INVENTORY_LIMIT:
                    raise ValueError("Retained worker inventory exceeds its evidence bound")
                evidence[name] = data
        yield evidence


def backup_bytes(root: Path, evidence: dict[str, bytes]) -> bytes:
    return json.dumps(
        {"source": str(root), "files": {k: v.hex() for k, v in evidence.items()}},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def verify_cutover(root: Path, evidence: dict[str, bytes]) -> None:
    private_storage(root.parent)
    saved = bounded_file(root.with_name(BACKUP), INVENTORY_LIMIT)
    digest = hashlib.sha256(saved).hexdigest().encode()
    if bounded_file(root.with_name(RECORD), 64) != digest or saved != backup_bytes(root, evidence):
        raise ValueError(f"The worker cutover record, backup and retained store differ at {root}.")


def require_worker_cutover() -> None:
    root = historical_workers()
    try:
        with locked_evidence(root) as evidence:
            if evidence or any(os.path.lexists(root.with_name(n)) for n in (RECORD, BACKUP)):
                verify_cutover(root, evidence)
    except (ValueError, OSError) as error:
        raise OperationError(
            FailureReport(
                code=ErrorCode.INCOMPATIBLE_PLUGIN,
                stage="worker_storage",
                message=f"Historical worker storage requires a verified cutover: {error}",
                hint=(
                    "Keep the retained environments and run setup-system migrate. "
                    "Review and confirm a current release descriptor for each desired plugin."
                ),
            )
        ) from error
