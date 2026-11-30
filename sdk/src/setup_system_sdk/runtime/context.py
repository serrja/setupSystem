"""A request-scoped context with explicitly granted provider operations."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

import anyio

from setup_system_sdk.adapters.processes import ExecutionProcesses
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.contracts.common import Values
from setup_system_sdk.contracts.enums.operation import ProviderMethod
from setup_system_sdk.contracts.manifests import Action
from setup_system_sdk.contracts.operations import ActionEvent, Executor, Receipt, StepPlan
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.ports.download import DownloadPort

type ProviderCall = Callable[[ProviderMethod, CapabilityRequest], Awaitable[Values | StepPlan]]


@dataclass(frozen=True)
class PluginContext:
    operation_id: UUID
    executor: Executor
    cancelled: anyio.Event
    emit: Callable[[ActionEvent], Awaitable[None]]
    provider_call: ProviderCall | None = None

    holdings: tuple[Resource, ...] = ()
    action: Action | None = None

    native_call: Callable[[], Awaitable[Receipt]] | None = None

    processes: ExecutionProcesses | None = None
    downloads: DownloadPort | None = None

    @property
    def io(self) -> WorkerThreadIO:
        if self.processes is None:
            raise ValueError("This worker call has no process budget")
        return WorkerThreadIO(self.processes, self.downloads)

    async def execute_native(self) -> Receipt:
        if self.native_call is None:
            raise ValueError("No native execution grant for this dispatch")
        if self.cancelled.is_set():
            raise ValueError("Authorization stopped before native execution")
        return await self.native_call()

    async def inspect_provider(self, request: CapabilityRequest) -> Values:
        if self.provider_call is None:
            raise ValueError("Provider calls are unavailable in this context")
        response = await self.provider_call(ProviderMethod.INSPECT, request)
        if not isinstance(response, dict):
            raise ValueError("Expected provider facts")
        return response

    async def plan_provider(self, request: CapabilityRequest) -> StepPlan:
        if self.provider_call is None:
            raise ValueError("Provider calls are unavailable in this context")
        response = await self.provider_call(ProviderMethod.PLAN, request)
        if not isinstance(response, StepPlan):
            raise ValueError("Expected a provider step")
        return response
