"""Versioned user-file receipt contracts and recovery decisions."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from setup_system_sdk.contracts.base import ContractModel
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.enums.resources import ReceiptState, RecoveryStep

RUN_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")
RunId = Annotated[str, Field(pattern="^" + RUN_ID.pattern + "$")]


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class ReceiptRecord(ContractModel):
    model_config = ConfigDict(strict=True, frozen=False)


class FileState(ReceiptRecord):
    sha256: Digest
    mode: int = Field(ge=0, le=0o777)
    uid: int = Field(ge=0)
    gid: int = Field(ge=0)


class CreatedDirectory(ReceiptRecord):
    relative: str
    device: int
    inode: int


class FileChange(ReceiptRecord):
    relative: str
    before: FileState | None
    backup: str | None
    previously_owned: bool
    after: FileState
    verified: bool = False
    restore_directory: CreatedDirectory | None = None
    retained_after: CreatedDirectory | None = None
    apply_directory: CreatedDirectory | None = None
    prepared_inode: int | None = None

    @model_validator(mode="after")
    def validate_backup(self) -> Self:
        expected = "files/" + self.relative if self.before is not None else None
        if self.backup != expected:
            raise ValueError("Backup does not match recorded original file")
        return self


class Operation(ReceiptRecord):
    schema_version: Literal[1] = 1
    run_id: RunId
    status: ReceiptState = ReceiptState.RUNNING
    files: list[FileChange]
    directories: list[CreatedDirectory] = Field(default_factory=list)
    requested_directories: list[str] = Field(default_factory=list)

    def publication_digest(self) -> str:
        """Bind immutable publication facts while allowing the restore journal to advance."""
        evidence = {
            "run_id": self.run_id,
            "files": [
                row.model_dump(
                    include={
                        "relative",
                        "before",
                        "after",
                        "backup",
                        "previously_owned",
                        "verified",
                    }
                )
                for row in self.files
            ],
            "requested_directories": self.requested_directories,
        }
        return digest(json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode())

    @model_validator(mode="after")
    def distinct_files(self) -> Self:
        if len({row.relative for row in self.files}) != len(self.files):
            raise ValueError("Duplicate operation targets")
        return self


class Ownership(ReceiptRecord):
    schema_version: Literal[1] = 1
    files: dict[str, Digest] = Field(default_factory=dict)
    last_operation: RunId | None = None
    publishing: dict[str, RunId] = Field(default_factory=dict)


def rollback_status(row: FileChange, current: FileState | None, *, published: bool) -> RecoveryStep:
    if current == row.before:
        return RecoveryStep.UNCHANGED
    if not published or current != row.after:
        return RecoveryStep.CONFLICT
    return RecoveryStep.WOULD_REMOVE if row.before is None else RecoveryStep.WOULD_RESTORE
