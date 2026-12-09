"""Public application facade with independently owned use cases."""

from __future__ import annotations

import asyncio
from uuid import UUID

from pydantic import SecretStr

from setup_system.diagnostics import Redactor, present_error
from setup_system.infrastructure.owned_task import run_owned
from setup_system.infrastructure.secrets import store_secret
from setup_system.runtime.catalog import Catalog
from setup_system.runtime.configuration import Configuration
from setup_system.runtime.extension_connection import ExtensionConnection
from setup_system.runtime.operations import Operations
from setup_system.runtime.review import Review
from setup_system.sdk.access import Interaction
from setup_system.sdk.application import (
    ActionRequest,
    Download,
    Operation,
    PluginConfiguration,
    PluginInfo,
    Preview,
)
from setup_system.sdk.errors.action import ActionError
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.plugins import (
    Result,
    Values,
)


class Runtime:
    def __init__(
        self,
        configuration: Configuration,
        catalog: Catalog,
        review: Review,
        operations: Operations,
        connection: ExtensionConnection,
    ) -> None:
        self.plugin_configuration = configuration
        self.catalog = catalog
        self.review = review
        self.operations = operations
        self.connection = connection

    async def plugins(self) -> tuple[PluginInfo, ...] | None:
        return await self.catalog.plugins()

    async def help(self, plugin_id: str) -> str | None:
        return await self.catalog.help(plugin_id)

    async def schema(self, plugin_id: str, action_id: str) -> FieldSpec:
        return await self.catalog.schema(plugin_id, action_id)

    async def choices(
        self,
        plugin_id: str,
        provider: str,
        query: str,
        overrides: Values,
    ) -> list[str] | None:
        return await self.review.choices(plugin_id, provider, query, overrides)

    async def inspect(self, plugin_id: str) -> Result:
        return await self.review.inspect(plugin_id)

    async def preview(self, request: ActionRequest) -> Preview:
        return await self.review.preview(request)

    def start(self, preview: Preview, interaction: Interaction) -> Operation:
        return self.operations.start(preview, interaction)

    def active_operation(self) -> Operation | None:
        return self.operations.active_operation()

    async def result(self, operation_id: UUID) -> Result:
        return await self.operations.result(operation_id)

    def cancel(self, operation_id: UUID) -> bool:
        return self.operations.cancel(operation_id)

    async def close(self) -> None:
        try:
            await run_owned(self.operations.close(), cancel_operation=False)
        finally:
            await run_owned(self.connection.close(), cancel_operation=False)

    async def configuration(self, plugin_id: str) -> PluginConfiguration:
        return await self.plugin_configuration.load(plugin_id)

    async def save(
        self, plugin_id: str, values: Values | None, revision: str
    ) -> PluginConfiguration:
        return await run_owned(
            asyncio.to_thread(self.plugin_configuration.save, plugin_id, values, revision),
            cancel_operation=False,
        )

    async def set_secret(self, plugin_id: str, value: SecretStr) -> str:
        self.catalog.registry.plugin(plugin_id)
        try:
            return str(await store_secret(plugin_id, value))
        except Exception as error:
            raise ActionError(present_error(error, Redactor((value.get_secret_value(),)))) from None

    async def download(self, source: str, sha256: str | None) -> Download:
        return await self.connection.download(source, sha256)

    async def connect(self, download_id: UUID) -> None:
        await self.connection.connect(download_id)
