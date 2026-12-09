from __future__ import annotations

from collections.abc import Awaitable
from typing import Protocol
from uuid import UUID

from pydantic import SecretStr

from setup_system.sdk._validation import Values
from setup_system.sdk.access import Interaction
from setup_system.sdk.models import (
    ActionRequest,
    Download,
    FieldSpec,
    Operation,
    PluginConfiguration,
    PluginInfo,
    Preview,
    Result,
)


class ApplicationAPI(Protocol):
    async def plugins(self) -> tuple[PluginInfo, ...] | None: ...

    async def configuration(self, plugin_id: str) -> PluginConfiguration: ...

    async def save(
        self, plugin_id: str, values: Values | None, revision: str
    ) -> PluginConfiguration: ...

    async def help(self, plugin_id: str) -> str | None: ...

    async def schema(self, plugin_id: str, action_id: str) -> FieldSpec: ...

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
