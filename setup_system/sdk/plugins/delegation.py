"""Prepare the reviewed action using its declared provider."""

from __future__ import annotations

from setup_system.sdk._validation import Inputs
from setup_system.sdk.plugins.context import PluginContext
from setup_system.sdk.plugins.outcomes import Outcome
from setup_system.sdk.plugins.results import Plan
from setup_system.sdk.system.providers import CapabilityRequest


async def delegated_plan(action: str, inputs: Inputs, context: PluginContext) -> Plan:
    if not context.action or context.action.id != action or not context.action.delegate:
        raise ValueError("No capability is registered for this action")
    step = await context.plan_provider(
        CapabilityRequest(
            capability=context.action.delegate,
            step_key=context.action.step_key,
            payload={
                "consumer": context.plugin_id,
                "action": action,
                "inputs": inputs.model_dump(mode="json"),
            },
        )
    )
    proposal = step.proposal()
    if proposal.outcome not in {Outcome.READY, Outcome.NO_CHANGES}:
        return proposal
    if not proposal.resources and proposal.outcome is Outcome.NO_CHANGES:
        return proposal
    return proposal.model_copy(update={"steps": (step,)})
