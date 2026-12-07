"""Merge selected rootless daemon values without reading Docker client credentials."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, JsonValue, TypeAdapter
from setup_plugin_linux.files.user_storage import capture_receipt, inside_home
from setup_plugin_linux.posix.commands import command

from setup_plugin_docker.enums import DockerResource
from setup_system.sdk.paths import PathService
from setup_system.sdk.plugins import (
    Inputs,
    Outcome,
    Plan,
    Resource,
    ResourceEffect,
    ResourceOwnership,
    Result,
)
from setup_system.sdk.processes import ThreadIO


class Daemon(Inputs):
    driver: Literal["local", "json-file"] = Field(
        description="Choose the supported log driver for this Docker configuration.",
        default="local",
        title="Container log driver",
    )
    log_size_mib: int = Field(
        description="Limit the size of an individual container log file in MiB.",
        default=10,
        ge=1,
        le=1024,
        title="Maximum log file size",
        json_schema_extra={"ui": {"units": "MiB"}},
    )
    log_files: int = Field(
        description="Set the maximum number of rotated log files kept per container.",
        default=3,
        ge=1,
        le=64,
        title="Number of rotated log files",
    )


def daemon_file(inputs: Daemon) -> tuple[Path, bytes]:
    root = PathService().current_user().config_dir
    path = inside_home(root / "docker/daemon.json")
    typ = TypeAdapter(dict[str, JsonValue])
    data = typ.validate_json(capture_receipt(path).data) if path.exists() else {}
    options = data.setdefault("log-opts", {})
    if not isinstance(options, dict):
        raise ValueError("Docker daemon log options require manual review")
    data["log-driver"] = inputs.driver
    options.update({"max-size": f"{inputs.log_size_mib}m", "max-file": str(inputs.log_files)})
    return path, typ.dump_json(data, indent=2) + b"\n"


ContextName = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}$")]


class RemoveContexts(Inputs):
    names: list[ContextName] = Field(
        min_length=1,
        max_length=32,
        description="Enter the exact inactive Docker context names.",
    )


def context_cleanup(
    io: ThreadIO, selection: RemoveContexts, inspect_host: Callable[[str], str | None]
) -> Plan:
    if len(set(selection.names)) != len(selection.names):
        raise ValueError("Select distinct client contexts")
    _, current = command(io, "/usr/bin/docker", "context", "show", capture=True)
    rows = []
    for name in sorted(selection.names):
        if name in {current.strip(), "default"}:
            return Plan(outcome=Outcome.BLOCKED, summary="Select an inactive, non-default context")
        host = inspect_host(name)
        if host is not None:
            rows.append(
                Resource(
                    kind=DockerResource.CONTEXT,
                    identity=name,
                    ownership=ResourceOwnership.PREEXISTING,
                    before=host,
                    effect=ResourceEffect.REMOVE,
                )
            )
    return Plan(
        outcome=Outcome.READY if rows else Outcome.NO_CHANGES,
        summary="Remove the listed inactive client contexts",
        resources=rows,
    )


def remove_contexts(io: ThreadIO, plan: Plan, inspect_host: Callable[[str], str | None]) -> Result:
    done: list[Resource] = []
    for r in plan.resources:
        current = inspect_host(r.identity)
        if current != r.before:
            return Result(outcome=Outcome.PARTIAL, message="Docker context changed", resources=done)
        rc, _ = command(io, "/usr/bin/docker", "context", "rm", r.identity)
        if rc or inspect_host(r.identity) is not None:
            return Result(
                outcome=Outcome.PARTIAL, message="Check the remaining contexts", resources=done
            )
        done.append(r.model_copy(update={"verified": True}))
    return Result(
        outcome=Outcome.CHANGED, message="Owned context removals verified", resources=done
    )
