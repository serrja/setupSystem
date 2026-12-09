"""Plan, create and retire Docker client contexts."""

from __future__ import annotations

from functools import partial

import anyio
from setup_system_plugin_linux.posix.commands import command

from setup_system.sdk.plugins import (
    ActionCall,
    Outcome,
    Plan,
    Resource,
    ResourceOwnership,
    Result,
    bounded,
)
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_docker import program_configuration as configuration
from setup_system_plugin_docker.adapters.status import submitted
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.enums import DockerResource
from setup_system_plugin_docker.mode import endpoint
from setup_system_plugin_docker.models import Context


def context_host(io: ThreadIO, executable: str, name: str) -> str | None:
    rc, names = command(io, executable, "context", "ls", "--format", "{{.Name}}", capture=True)
    if rc:
        raise ValueError("Docker could not enumerate client contexts")
    if name not in names.splitlines():
        return None
    rc, host = command(
        io,
        executable,
        "context",
        "inspect",
        name,
        "--format",
        "{{.Endpoints.docker.Host}}",
        capture=True,
    )
    if rc:
        raise ValueError("Docker context changed during inspection")
    return host.strip()


@bounded
def create_plan(call: ActionCall[Settings, Context]) -> Plan:
    settings, inputs = call.settings, call.inputs
    host = context_host(call.io, str(settings.executable), inputs.name)
    desired = endpoint(settings)
    if host and host != desired:
        return Plan(
            outcome=Outcome.BLOCKED, summary="An existing context uses a different endpoint"
        )
    return Plan(
        summary=f"Register context {inputs.name} for {desired}",
        outcome=Outcome.NO_CHANGES if host else Outcome.READY,
        resources=[
            Resource(
                kind=DockerResource.CONTEXT,
                identity=inputs.name,
                ownership=ResourceOwnership.PREEXISTING if host else ResourceOwnership.CREATED,
                before=host,
                after=desired,
                cleanup=host is None,
            )
        ],
    )


@bounded
def create(call: ActionCall[Settings, Context], plan: Plan) -> Result:
    settings, inputs = call.settings, call.inputs
    rc, _ = command(
        call.io,
        str(settings.executable),
        "context",
        "create",
        inputs.name,
        "--docker",
        "host=" + endpoint(settings),
    )
    return submitted(rc, plan)


async def verify_created(call: ActionCall[Settings, Context], plan: Plan) -> Result:
    ok = await anyio.to_thread.run_sync(
        context_host, call.io, str(call.settings.executable), call.inputs.name
    ) == endpoint(call.settings)
    return Result.observed(
        outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
        message="Docker state verified" if ok else "Docker state differs",
        resources=plan.resources,
    )


@bounded
def removal_plan(call: ActionCall[Settings, configuration.RemoveContexts]) -> Plan:
    return configuration.context_cleanup(
        call.io,
        str(call.settings.executable),
        call.inputs,
        partial(context_host, call.io, str(call.settings.executable)),
    )


@bounded
def remove(call: ActionCall[Settings, configuration.RemoveContexts], plan: Plan) -> Result:
    return configuration.remove_contexts(
        call.io,
        str(call.settings.executable),
        plan,
        partial(context_host, call.io, str(call.settings.executable)),
    )


async def verify_removed(
    call: ActionCall[Settings, configuration.RemoveContexts], plan: Plan
) -> Result:
    states = await anyio.to_thread.run_sync(
        lambda: [
            context_host(call.io, str(call.settings.executable), r.identity) for r in plan.resources
        ]
    )
    return Result.observed(
        outcome=Outcome.COMPLETE if not any(states) else Outcome.PARTIAL,
        message="Inspected the selected client contexts",
        resources=plan.resources,
    )
