"""Plugin catalog, worker execution and system authorization interfaces."""

from collections.abc import Awaitable, Callable, Iterable
from contextlib import AbstractAsyncContextManager, AbstractContextManager
from typing import Protocol
from uuid import UUID

import anyio
from pydantic import SecretBytes, SecretStr
from setup_system_sdk.contracts.common import Values
from setup_system_sdk.contracts.failures import FailureReport
from setup_system_sdk.contracts.manifests import Requirement
from setup_system_sdk.contracts.native_execution import ProviderBinding, TrustedExecution
from setup_system_sdk.contracts.operations import ActionEvent, Executor, Receipt, Snapshot, StepPlan
from setup_system_sdk.contracts.transport import ReplyBody, RequestBody
from setup_system_sdk.runtime.context import ProviderCall

from setup_system.domain.releases import Activation, CatalogEntry, SelectedRelease
from setup_system.domain.settings import SavedValues


class PluginRegistry(Protocol):
    def resolve(self, plugin_id: str) -> Activation: ...
    def resolve_executor(self, identity: Executor) -> Activation: ...
    def provider(self, requirement: Requirement) -> Activation: ...
    def leases(self, identities: set[Executor]) -> AbstractContextManager[None]: ...


class ReleaseCatalog(Protocol):
    def guides(self, release: Activation) -> dict[str, str]: ...
    def entries(self) -> tuple[CatalogEntry, ...]: ...
    def installed(self) -> tuple[CatalogEntry, ...]: ...
    async def preview(self, url: str) -> SelectedRelease: ...
    async def install(
        self,
        release: SelectedRelease,
        digest: str,
        validate: Callable[[Activation], Awaitable[None]],
        progress: Callable[[str], Awaitable[None]] | None,
    ) -> Activation: ...
    def enable(self, plugin: str, enabled: bool) -> None: ...
    def removal_files(self, plugin: str) -> tuple[str, ...]: ...
    def remove(self, plugin: str, files: tuple[str, ...]) -> None: ...


class WorkerClient(Protocol):
    async def call[R: ReplyBody](
        self,
        release: Activation,
        request: RequestBody[R],
        *,
        execute: bool = False,
        route: ProviderCall | None = None,
        native: Callable[[], Awaitable[Receipt]] | None = None,
        emit: Callable[[ActionEvent], Awaitable[None]] | None = None,
        cancel: anyio.Event | None = None,
    ) -> R: ...


class ExecutionTrust(Protocol):
    def resolve(
        self,
        step: StepPlan,
        providers: dict[str, ProviderBinding] | None = None,
    ) -> TrustedExecution: ...


class NativeLauncher(Protocol):
    @property
    def trust(self) -> ExecutionTrust: ...
    async def execute(
        self,
        record: TrustedExecution,
        snapshot: Snapshot,
        step: StepPlan,
        secret: SecretBytes,
        cancel: anyio.Event | None = None,
        providers: dict[str, ProviderBinding] | None = None,
    ) -> Receipt: ...


class ProfileStore(Protocol):
    async def save_secret(self, plugin: str, secret: SecretStr) -> UUID: ...
    async def read(self, plugin: str) -> SavedValues: ...
    async def write(
        self, plugin: str, values: Values, version: int, revision: str
    ) -> SavedValues: ...


class AcquireLocks(Protocol):
    def __call__(
        self, keys: Iterable[str], *, wait: bool, cancelled: anyio.Event | None = None
    ) -> AbstractAsyncContextManager[bool]: ...


class FailureJournal(Protocol):
    async def emit_failure(
        self,
        detail: FailureReport,
        failure: BaseException,
        *,
        stage: str,
        plugin_id: str | None = None,
    ) -> None: ...
