"""Read platform information through the selected Debian generation."""

from __future__ import annotations

from typing import ClassVar, Literal

from setup_plugin_debian.adapters import inspection, platform
from setup_system.sdk.plugins import Inputs, PluginContext, Result, StepPlan, Values, run_sync
from setup_system.sdk.system import CapabilityRequest


class PlatformRequest(Inputs):
    detail: Literal["target", "session", "observations"] = "target"


class PlatformProvider:
    request_model: ClassVar[type[Inputs]] = PlatformRequest

    async def inspect(self, request: CapabilityRequest, context: PluginContext) -> Values:
        query = PlatformRequest.model_validate(request.payload)
        arch, supported = await run_sync(platform.current_target, context.io)
        facts: Values = {"arch": arch, "supported": supported}
        if supported:
            facts["boot"] = await run_sync(platform.current_boot_identity)
            if query.detail == "session":
                state = await run_sync(inspection.inspect_system, context.io, context.user.home)
                facts["session"] = state.model_dump(mode="json")
            elif query.detail == "observations":
                facts["observations"] = list(
                    await run_sync(inspection.observations, context.io, context.user.home)
                )
        return facts

    async def plan(self, request: CapabilityRequest, context: PluginContext) -> StepPlan:
        raise ValueError("Platform facts support inspection only")

    async def readback(self, step: StepPlan, context: PluginContext) -> Result:
        raise ValueError("Platform facts support inspection only")
