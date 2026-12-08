"""Remove and verify explicit dangling image digests."""

from __future__ import annotations

from setup_system_plugin_linux.posix.commands import command

from setup_system.sdk.plugins import (
    ActionCall,
    Outcome,
    Plan,
    Resource,
    ResourceEffect,
    ResourceOwnership,
    Result,
    bounded,
    run_sync,
)
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_docker.adapters.status import submitted
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.enums import DockerResource
from setup_system_plugin_docker.mode import endpoint
from setup_system_plugin_docker.models import Image


def unused_images(io: ThreadIO, settings: Settings) -> list[str] | None:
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
    return sorted(set(images.splitlines())) or None


@bounded
def prune_plan(call: ActionCall[Settings, Image]) -> Plan:
    settings, inputs = call.settings, call.inputs
    rows = unused_images(call.io, settings)
    if rows is None or inputs.digest not in rows:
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
