"""A capability provider selected for one request by the composition root."""

from __future__ import annotations

from typing import ClassVar, Protocol

from setup_system_sdk.contracts.common import Inputs, Values
from setup_system_sdk.contracts.operations import Receipt, Result, StepPlan
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.runtime.context import PluginContext


class Provider(Protocol):
    request_model: ClassVar[type[Inputs]]

    async def inspect(self, request: CapabilityRequest, context: PluginContext) -> Values: ...
    async def plan(self, request: CapabilityRequest, context: PluginContext) -> StepPlan: ...
    async def execute(self, step: StepPlan, context: PluginContext) -> Receipt: ...
    async def readback(
        self, step: StepPlan, receipt: Receipt | None, context: PluginContext
    ) -> Result: ...
