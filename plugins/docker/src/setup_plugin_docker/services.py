"""Plan system provider and user systemd service transitions."""

from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.posix.commands import command
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import ResourceOwnership
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.runtime.bindings import ActionCall, bounded
from setup_system_sdk.runtime.delegation import delegated_plan

from setup_plugin_docker.adapters.status import submitted
from setup_plugin_docker.enums import DockerAction, DockerResource, EngineMode
from setup_plugin_docker.integration_actions import USER_SERVICE_TRANSITIONS
from setup_plugin_docker.models import Settings


async def system_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    if call.settings.mode is not EngineMode.ROOTFUL:
        return Plan(outcome=Outcome.BLOCKED, summary="Select rootful daemon mode first")
    if call.context is None:
        raise ValueError("System service planning requires a provider context")
    return await delegated_plan(call.action_id, call.inputs, call.context)


@bounded
def user_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    if call.settings.mode is EngineMode.ROOTFUL:
        return Plan(
            outcome=Outcome.BLOCKED,
            summary="Choose the system service action for rootful Docker",
        )
    rc, state = command(
        call.io,
        "/usr/bin/systemctl",
        "--user",
        "show",
        "docker.service",
        "--property=LoadState,ActiveState",
        capture=True,
    )
    if rc or "LoadState=loaded" not in state.splitlines():
        return Plan(outcome=Outcome.BLOCKED, summary="A loaded rootless user service is required")
    active = next(
        (v.partition("=")[2] for v in state.splitlines() if v.startswith("ActiveState=")),
        "",
    )
    if active not in {"active", "inactive"}:
        return Plan(
            outcome=Outcome.BLOCKED,
            summary="Wait for the current Docker service transition",
        )
    desired = USER_SERVICE_TRANSITIONS[DockerAction(call.action_id)][1]
    return Plan(
        outcome=Outcome.NO_CHANGES if active == desired else Outcome.READY,
        summary=f"Set the rootless Docker user service to {desired}",
        resources=[
            Resource(
                kind=DockerResource.SERVICE,
                identity="user/docker.service",
                ownership=ResourceOwnership.MODIFIED,
                before=active,
                after=desired,
            )
        ],
        warnings=["Starting or stopping this daemon affects its workloads."],
    )


@bounded
def transition(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    action_id = call.action_id
    rc, _ = command(
        call.io,
        "/usr/bin/systemctl",
        "--user",
        USER_SERVICE_TRANSITIONS[DockerAction(action_id)][0],
        "docker.service",
    )
    return submitted(rc, plan)


async def verify_user(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    rc, actual = await run_sync(
        command,
        call.io,
        "/usr/bin/systemctl",
        "--user",
        "show",
        "docker.service",
        "--property=ActiveState",
        "--value",
        capture=True,
    )
    ok = rc == 0 and actual.strip() == USER_SERVICE_TRANSITIONS[DockerAction(call.action_id)][1]
    return Result.observed(
        outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
        message="Docker state verified" if ok else "Docker state differs",
        resources=plan.resources,
    )
