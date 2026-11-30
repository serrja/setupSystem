"""Remove and verify explicit dangling image digests."""

from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.posix.commands import command
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import ResourceEffect, ResourceOwnership
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.runtime.bindings import ActionCall, bounded

from setup_plugin_docker.adapters.status import submitted
from setup_plugin_docker.enums import DockerResource
from setup_plugin_docker.mode import endpoint
from setup_plugin_docker.models import Image, Settings


def unused_images(io: WorkerThreadIO, settings: Settings) -> list[str]:
    rc, images = command(
        io,
        "/usr/bin/docker",
        "--host",
        endpoint(settings),
        "image",
        "ls",
        "--filter",
        "dangling=true",
        "--no-trunc",
        "--quiet",
        capture=True,
    )
    if rc:
        raise ValueError("Cannot inspect unused images on the selected Docker daemon")
    return sorted(set(images.splitlines()))


@bounded
def prune_plan(call: ActionCall[Settings, Image]) -> Plan:
    settings, inputs = call.settings, call.inputs
    if inputs.digest not in unused_images(call.io, settings):
        return Plan(outcome=Outcome.BLOCKED, summary="The image is no longer dangling")
    rc, containers = command(
        call.io,
        "/usr/bin/docker",
        "--host",
        endpoint(settings),
        "ps",
        "--all",
        "--filter",
        "ancestor=" + inputs.digest,
        "--format",
        "{{.ID}}",
        capture=True,
    )
    if rc or containers.strip():
        return Plan(outcome=Outcome.BLOCKED, summary="A container may require this image")
    return Plan(
        summary=f"Remove only image {inputs.digest} from {endpoint(settings)}",
        warnings=["This deletion is irreversible. Volumes are preserved."],
        resources=[
            Resource(
                kind=DockerResource.IMAGE,
                identity=endpoint(settings) + "/" + inputs.digest,
                ownership=ResourceOwnership.PREEXISTING,
                effect=ResourceEffect.REMOVE,
                before=inputs.digest,
            )
        ],
    )


@bounded
def prune(call: ActionCall[Settings, Image], plan: Plan) -> Result:
    settings, inputs = call.settings, call.inputs
    rc, _ = command(
        call.io,
        "/usr/bin/docker",
        "--host",
        endpoint(settings),
        "image",
        "rm",
        "--no-prune",
        inputs.digest,
    )
    return submitted(rc, plan)


async def verify_pruned(call: ActionCall[Settings, Image], plan: Plan) -> Result:
    settings, inputs = call.settings, call.inputs
    rc, images = await run_sync(
        command,
        call.io,
        "/usr/bin/docker",
        "--host",
        endpoint(settings),
        "image",
        "ls",
        "--all",
        "--no-trunc",
        "--quiet",
        capture=True,
    )
    ok = rc == 0 and inputs.digest not in images.splitlines()
    return Result.observed(
        outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
        message="Docker state verified" if ok else "Docker state differs",
        resources=plan.resources,
    )
