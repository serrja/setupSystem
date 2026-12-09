"""Plan system provider and user systemd service transitions."""

from __future__ import annotations

from functools import partial

import anyio
from setup_system_plugin_linux.posix.commands import command

from setup_system.sdk.plugins import (
    ActionCall,
    Inputs,
    Outcome,
    Plan,
    Resource,
    ResourceOwnership,
    Result,
    bounded,
)
from setup_system_plugin_docker.adapters.status import submitted
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.enums import DockerAction, DockerResource, EngineMode
from setup_system_plugin_docker.integration_actions import USER_SERVICE_TRANSITIONS


async def system_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    if call.settings.mode is not EngineMode.ROOTFUL:
        return Plan(outcome=Outcome.BLOCKED, summary="Select rootful daemon mode first")
    if call.context is None:
        raise ValueError("System service planning requires a provider context")
    return await call.context.plan_declared(call.action_id, call.inputs)


@bounded
def user_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    if call.settings.mode is EngineMode.ROOTFUL:
        return Plan(
            outcome=Outcome.BLOCKED,
            summary="Choose the system service action for rootful Docker",
        )
    rc, state = command(
        call.io,
        str(call.settings.systemctl),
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
        str(call.settings.systemctl),
        "--user",
        USER_SERVICE_TRANSITIONS[DockerAction(action_id)][0],
        "docker.service",
    )
    return submitted(rc, plan)


async def verify_user(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    rc, actual = await anyio.to_thread.run_sync(
        partial(
            command,
            call.io,
            str(call.settings.systemctl),
            "--user",
            "show",
            "docker.service",
            "--property=ActiveState",
            "--value",
            capture=True,
        )
    )
    ok = rc == 0 and actual.strip() == USER_SERVICE_TRANSITIONS[DockerAction(call.action_id)][1]
    return Result.observed(
        outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
        message="Docker state verified" if ok else "Docker state differs",
        resources=plan.resources,
    )
