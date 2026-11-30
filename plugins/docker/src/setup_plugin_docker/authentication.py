"""Plan and verify access to the selected registry's credential store."""

from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.posix.commands import command
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.runtime.bindings import ActionCall, bounded

from setup_plugin_docker import registry
from setup_plugin_docker.adapters.status import submitted
from setup_plugin_docker.enums import CredentialState
from setup_plugin_docker.models import Settings
from setup_plugin_docker.registry import Registry


@bounded
def login_plan(call: ActionCall[Settings, registry.SignIn]) -> Plan:
    return registry.login_plan(call.io, call.inputs)


@bounded
def login(call: ActionCall[Settings, registry.SignIn], plan: Plan) -> Result:
    return registry.login(call.io, call.inputs, plan)


async def verify_login(call: ActionCall[Settings, registry.SignIn], plan: Plan) -> Result:
    current = await run_sync(registry.presence, call.io, call.inputs)
    return Result(
        outcome=Outcome.COMPLETE
        if current == CredentialState.PRESENT
        else Outcome.NEEDS_USER_ACTION,
        message="Checked local credential presence for the selected registry",
    )


@bounded
def logout_plan(call: ActionCall[Settings, Registry]) -> Plan:
    inputs = call.inputs
    action_id = call.action_id
    state = registry.presence(call.io, inputs)
    if state != CredentialState.MANUAL:
        return Plan(
            outcome=Outcome.READY if state == CredentialState.PRESENT else Outcome.NO_CHANGES,
            summary=f"Sign out of {inputs.host} in the local Docker credential store",
            warnings=["Remote tokens can remain valid on other devices."],
        )
    return Plan(
        outcome=Outcome.NEEDS_USER_ACTION,
        summary=(
            f"In a terminal run docker {action_id} {inputs.host}. "
            "Use a configured credential helper before login. Check the registry "
            "account for remote tokens."
        ),
    )


@bounded
def logout(call: ActionCall[Settings, Registry], plan: Plan) -> Result:
    inputs = call.inputs
    rc, _ = command(call.io, "/usr/bin/docker", "logout", inputs.host)
    return submitted(rc, plan)


async def verify_logout(call: ActionCall[Settings, Registry], plan: Plan) -> Result:
    current = await run_sync(registry.presence, call.io, call.inputs)
    return Result(
        outcome=Outcome.COMPLETE if current == CredentialState.ABSENT else Outcome.PARTIAL,
        message="Checked the selected registry's local credential helper",
    )
