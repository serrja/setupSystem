"""Plan, create and retire Docker client contexts."""

from functools import partial

from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.posix.commands import command
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import ResourceOwnership
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.runtime.bindings import ActionCall, bounded

from setup_plugin_docker import configuration
from setup_plugin_docker.adapters.status import submitted
from setup_plugin_docker.enums import DockerResource
from setup_plugin_docker.mode import endpoint
from setup_plugin_docker.models import Context, Settings


def context_host(io: WorkerThreadIO, name: str) -> str | None:
    rc, names = command(
        io, "/usr/bin/docker", "context", "ls", "--format", "{{.Name}}", capture=True
    )
    if rc:
        raise ValueError("Docker could not enumerate client contexts")
    if name not in names.splitlines():
        return None
    rc, host = command(
        io,
        "/usr/bin/docker",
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
    host = context_host(call.io, inputs.name)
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
        "/usr/bin/docker",
        "context",
        "create",
        inputs.name,
        "--docker",
        "host=" + endpoint(settings),
    )
    return submitted(rc, plan)


async def verify_created(call: ActionCall[Settings, Context], plan: Plan) -> Result:
    ok = await run_sync(context_host, call.io, call.inputs.name) == endpoint(call.settings)
    return Result.observed(
        outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
        message="Docker state verified" if ok else "Docker state differs",
        resources=plan.resources,
    )


@bounded
def removal_plan(call: ActionCall[Settings, configuration.RemoveContexts]) -> Plan:
    return configuration.context_cleanup(call.io, call.holdings, partial(context_host, call.io))


@bounded
def remove(call: ActionCall[Settings, configuration.RemoveContexts], plan: Plan) -> Result:
    return configuration.remove_contexts(call.io, plan, partial(context_host, call.io))


async def verify_removed(
    call: ActionCall[Settings, configuration.RemoveContexts], plan: Plan
) -> Result:
    states = await run_sync(lambda: [context_host(call.io, r.identity) for r in plan.resources])
    return Result.observed(
        outcome=Outcome.COMPLETE if not any(states) else Outcome.PARTIAL,
        message="Inspected the selected client contexts",
        resources=plan.resources,
    )
