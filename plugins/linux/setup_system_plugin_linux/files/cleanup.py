"""Remove only the explicitly reviewed regular file."""

from __future__ import annotations

import os
from contextlib import suppress
from pathlib import Path
from uuid import uuid4

from setup_system.sdk.plugins import (
    FileResourceKind,
    Outcome,
    Plan,
    Resource,
    ResourceEffect,
    ResourceOwnership,
    Result,
)
from setup_system_plugin_linux.files.file_publication import observe
from setup_system_plugin_linux.files.managed_files import state_at
from setup_system_plugin_linux.files.user_storage import inside_home, private_directory
from setup_system_plugin_linux.posix.atomic_rename import rename_new


def file_removal(path: Path) -> Plan:
    target = inside_home(path)
    state = observe(target)
    if state is None:
        return Plan(outcome=Outcome.NO_CHANGES, summary="The selected file is absent")
    return Plan(
        summary=f"Remove {target}",
        resources=[
            Resource(
                kind=FileResourceKind.FILE,
                identity=str(target),
                ownership=ResourceOwnership.PREEXISTING,
                before=state.sha256,
                permissions=state.mode,
                effect=ResourceEffect.REMOVE,
            )
        ],
    )


def remove_file(path: Path, plan: Plan) -> Result:
    if file_removal(path) != plan or plan.outcome != Outcome.READY:
        return Result(outcome=Outcome.BLOCKED, message="The selected file changed")
    target = inside_home(path)
    (reviewed,) = plan.resources
    with private_directory(target.parent, create=False) as parent:
        claim = f".{target.name}.setup-system-remove-{uuid4().hex}"
        rename_new(parent, target.name, parent, claim)
        try:
            state = state_at(parent, claim)
            if state is None or (state.sha256, state.mode) != (
                reviewed.before,
                reviewed.permissions,
            ):
                raise ValueError(f"The selected file changed during removal: {target}")
            os.unlink(claim, dir_fd=parent)
        except (ValueError, OSError):
            with suppress(FileExistsError, FileNotFoundError):
                rename_new(parent, claim, parent, target.name)
            raise
        os.fsync(parent)
    return Result.observed(
        outcome=Outcome.CHANGED, message="Reviewed file removed", resources=plan.resources
    )
