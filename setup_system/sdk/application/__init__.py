"""Public application operations used by the configuration interface."""

from __future__ import annotations

from collections.abc import Awaitable
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from pydantic import Field, SecretStr

from setup_system.sdk._validation import Inputs, Values
from setup_system.sdk.access import Interaction
from setup_system.sdk.plugins import Action, Plan, Result


class PluginInfo(Inputs):
    plugin_id: str
    name: str
    version: str
    enabled: bool
    actions: tuple[Action, ...] | None = None
    load_error: str | None = None


class PluginConfiguration(Inputs):
    schema_fields: Values
    saved: Values = Field(repr=False)
    effective: Values = Field(repr=False)
    environment: frozenset[str]
    error: str | None = None


class ActionRequest(Inputs):
    plugin_id: str
    action_id: str
    inputs: Values = Field(default_factory=dict, repr=False)
    overrides: Values = Field(default_factory=dict, repr=False)


class Preview(Inputs):
    request: ActionRequest = Field(repr=False)
    plan: Plan
    settings_digest: str


class OperationStatus(StrEnum):
    RUNNING = "Running"
    COMPLETE = "Complete"


class Operation(Inputs):
    id: UUID
    plugin_id: str
    status: OperationStatus
    can_cancel: bool


class Download(Inputs):
    id: UUID
    filename: str
    sha256: str
    size_bytes: int


class ApplicationAPI(Protocol):
    async def plugins(self) -> tuple[PluginInfo, ...] | None: ...

    async def configuration(self, plugin_id: str) -> PluginConfiguration: ...

    async def save(self, plugin_id: str, values: Values | None) -> PluginConfiguration: ...

    async def help(self, plugin_id: str) -> str | None: ...

    async def schema(self, plugin_id: str, action_id: str) -> Values: ...

    async def set_secret(self, plugin_id: str, value: SecretStr) -> str: ...

    async def choices(
        self, plugin_id: str, provider: str, query: str, overrides: Values
    ) -> list[str] | None: ...

    async def inspect(self, plugin_id: str) -> Result: ...

    async def preview(self, request: ActionRequest) -> Preview: ...

    def start(self, preview: Preview, interaction: Interaction) -> Operation: ...

    def active_operation(self) -> Operation | None: ...

    def result(self, operation_id: UUID) -> Awaitable[Result]: ...

    def cancel(self, operation_id: UUID) -> bool: ...

    async def download(self, source: str, sha256: str | None) -> Download: ...

    async def connect(self, download_id: UUID) -> None: ...

    async def close(self) -> None: ...


__all__ = [
    "ActionRequest",
    "ApplicationAPI",
    "Download",
    "Operation",
    "OperationStatus",
    "PluginConfiguration",
    "PluginInfo",
    "Preview",
]
