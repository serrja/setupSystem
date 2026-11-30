from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Plan
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.runtime.context import PluginContext


async def delegated_plan(action: str, inputs: Inputs, context: PluginContext) -> Plan:
    if not context.action or context.action.id != action or not context.action.delegate:
        raise ValueError("No capability is registered for this action")
    cap = context.action.delegate
    request = CapabilityRequest(
        capability=cap,
        step_key=context.action.step_key,
        payload={
            "release_digest": context.executor.release_digest,
            "consumer": context.executor.plugin_id,
            "action": action,
            "inputs": inputs.model_dump(mode="json"),
        },
    )
    facts = await context.inspect_provider(request)
    proposal = Plan.model_validate(facts["proposal"])
    if proposal.outcome not in {Outcome.READY, Outcome.NO_CHANGES}:
        return proposal.model_copy(update={"resources": []})
    if not proposal.resources and proposal.outcome is Outcome.NO_CHANGES:
        return proposal
    step = await context.plan_provider(request)
    if step.resources != tuple(proposal.resources) or step.proposal() != proposal:
        raise ValueError("Provider facts changed during preview")
    return proposal.model_copy(update={"steps": (step,)})
