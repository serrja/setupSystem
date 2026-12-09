"""Remove and verify explicit dangling image digests."""

from __future__ import annotations

from functools import partial

import anyio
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
)
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_docker.adapters.status import submitted
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.enums import DockerResource
from setup_system_plugin_docker.mode import reviewed_endpoint
from setup_system_plugin_docker.models import Image


def unused_images(io: ThreadIO, settings: Settings) -> list[str] | None:
    return _unused_images(io, settings, reviewed_endpoint(io, settings))


def _unused_images(io: ThreadIO, settings: Settings, endpoint: str) -> list[str] | None:
    rc, images = command(
        io,
        str(settings.executable),
        "--host",
        endpoint,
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
    endpoint = reviewed_endpoint(call.io, settings)
    rows = _unused_images(call.io, settings, endpoint)
    if rows is None or inputs.digest not in rows:
        return Plan(outcome=Outcome.BLOCKED, summary="The image is no longer dangling")
    rc, containers = command(
        call.io,
        str(settings.executable),
        "--host",
        endpoint,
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
        summary=f"Remove only image {inputs.digest} from {endpoint}",
        warnings=["This deletion is irreversible. Volumes are preserved."],
        resources=[
            Resource(
                kind=DockerResource.IMAGE,
                identity=endpoint + "/" + inputs.digest,
                ownership=ResourceOwnership.PREEXISTING,
                effect=ResourceEffect.REMOVE,
                before=inputs.digest,
            )
        ],
    )


@bounded
def prune(call: ActionCall[Settings, Image], plan: Plan) -> Result:
    settings, inputs = call.settings, call.inputs
    endpoint = reviewed_endpoint(call.io, settings)
    if plan.resource(DockerResource.IMAGE).identity != endpoint + "/" + inputs.digest:
        return Result(outcome=Outcome.BLOCKED, message="The reviewed Docker Engine differs")
    rc, _ = command(
        call.io,
        str(settings.executable),
        "--host",
        endpoint,
        "image",
        "rm",
        "--no-prune",
        inputs.digest,
    )
    return submitted(rc, plan)


async def verify_pruned(call: ActionCall[Settings, Image], plan: Plan) -> Result:
    settings, inputs = call.settings, call.inputs
    endpoint = await anyio.to_thread.run_sync(reviewed_endpoint, call.io, settings)
    rc, images = await anyio.to_thread.run_sync(
        partial(
            command,
            call.io,
            str(settings.executable),
            "--host",
            endpoint,
            "image",
            "ls",
            "--all",
            "--no-trunc",
            "--quiet",
            capture=True,
        )
    )
    ok = rc == 0 and inputs.digest not in images.splitlines()
    return Result.observed(
        outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
        message="Docker state verified" if ok else "Docker state differs",
        resources=plan.resources,
    )
