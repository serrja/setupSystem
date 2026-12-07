from __future__ import annotations

from typing import Literal

from pydantic import Field, JsonValue

from setup_system.sdk._permissions import Permission
from setup_system.sdk._validation import ActionId, Identifier, Inputs
from setup_system.sdk.plugins.form_types import StorageScope
from setup_system.sdk.plugins.outcomes import ActionMode


class UIHints(Inputs):
    widget: str | None = None
    group: str | None = None
    order: int = 0
    choice_provider: Identifier | None = None
    allow_custom: bool = False
    readonly: bool = False
    secret: bool = False
    units: str | None = None
    visible_when: dict[Identifier, JsonValue] = Field(default_factory=dict)
    enabled_when: dict[Identifier, JsonValue] = Field(default_factory=dict)
    depends_on: tuple[Identifier, ...] = ()
    affects_privilege: bool = False
    requires_restart: bool = False
    storage: StorageScope = StorageScope.SETTINGS


class Requirement(Inputs):
    id: ActionId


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
