from __future__ import annotations

from typing import Literal

from pydantic import Field

from setup_system.sdk._validation import ActionId, Identifier
from setup_system.sdk.enums import ActionMode
from setup_system.sdk.enums.permission import Permission
from setup_system.sdk.models.inputs import Inputs
from setup_system.sdk.models.requirement import Requirement


class Action(Inputs):
    step_key: Identifier
    delegate: ActionId | None = None
    requires: tuple[Requirement, ...] = ()

    cleanup_phase: Literal["remote", "local", "program"] | None = None
    id: ActionId
    label: str
    shortcut: str | None = Field(default=None, min_length=1, max_length=128)
    page: Literal["actions", "accounts"] = "actions"
    target: Identifier | None = None
    permissions: list[Permission] = Field(default_factory=list)
    mode: ActionMode
    description: str = ""
