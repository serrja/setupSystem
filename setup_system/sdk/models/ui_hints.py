from __future__ import annotations

from pydantic import Field, JsonValue

from setup_system.sdk._validation import Identifier, Inputs
from setup_system.sdk.enums.storage_scope import StorageScope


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
