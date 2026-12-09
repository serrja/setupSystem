"""Capability calls between extensions."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from setup_system.sdk._validation import Values
from setup_system.sdk.models.capability_request import CapabilityRequest

if TYPE_CHECKING:
    from setup_system.sdk.models import Result, StepPlan
    from setup_system.sdk.plugins.context import PluginContext


class Provider(Protocol):
    async def inspect(self, request: CapabilityRequest, context: PluginContext) -> Values: ...

    async def plan(self, request: CapabilityRequest, context: PluginContext) -> StepPlan: ...

    async def readback(self, step: StepPlan, context: PluginContext) -> Result: ...
