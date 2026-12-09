"""Plan capability-backed and local inspection actions."""

from __future__ import annotations

import asyncio
import os

from setup_system.errors.catalog import ERROR_ACTION_HANDLER_UNAVAILABLE
from setup_system.sdk.configuration import ExecutableSettings, PluginSettings
from setup_system.sdk.errors import SetupError
from setup_system.sdk.plugins import (
    ActionDefinition,
    FileResourceKind,
    Inputs,
    LifecycleAction,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    ResourceOwnership,
    Result,
)
from setup_system.sdk.system import CapabilityRequest


async def plan_declared(action_id: str, inputs: Inputs, context: PluginContext) -> Plan:
    action = context.action
    if action is None or action.id != action_id or action.delegate is None:
        raise SetupError(ERROR_ACTION_HANDLER_UNAVAILABLE, action_id)
    step = await context.plan_provider(
        CapabilityRequest(
            capability=action.delegate,
            step_key=action.step_key,
            payload={
                "consumer": context.plugin_id,
                "action": action_id,
                "inputs": inputs.model_dump(mode="json"),
            },
        )
    )
    plan = step.proposal()
    return plan.model_copy(update={"steps": (step,)}) if plan.outcome is Outcome.READY else plan


async def inspect_executable(settings: ExecutableSettings) -> Result:
    path = settings.executable
    present = await asyncio.to_thread(lambda: path.is_file() and os.access(path, os.X_OK))
    resources = (
        [
            Resource(
                kind=FileResourceKind.EXECUTABLE,
                identity=str(path),
                ownership=ResourceOwnership.PREEXISTING,
            )
        ]
        if present
        else []
    )
    return Result(
        outcome=Outcome.NO_CHANGES if present else Outcome.BLOCKED,
        message="Program present" if present else "Program executable unavailable",
        resources=resources,
    )


async def prepare_action(
    definition: ActionDefinition, settings: PluginSettings, inputs: Inputs, context: PluginContext
) -> Plan:
    action = definition.metadata
    if definition.planner is not None:
        return await definition.planner(action.id, settings, inputs, context)
    if action.delegate:
        return await plan_declared(action.id, inputs, context)
    if action.id == LifecycleAction.CHECK and isinstance(settings, ExecutableSettings):
        status = await inspect_executable(settings)
        return Plan(outcome=status.outcome, summary=status.message, resources=status.resources)
    raise SetupError(ERROR_ACTION_HANDLER_UNAVAILABLE, action.id)
