"""Merge selected rootless daemon values without reading Docker client credentials."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic import JsonValue, TypeAdapter
from setup_system_plugin_linux.files.user_storage import capture_receipt, inside_home
from setup_system_plugin_linux.posix.commands import command

from setup_system.sdk.paths import user_paths
from setup_system.sdk.plugins import (
    Outcome,
    Plan,
    Resource,
    ResourceEffect,
    ResourceOwnership,
    Result,
)
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_docker.enums import DockerResource
from setup_system_plugin_docker.models.daemon import Daemon as Daemon
from setup_system_plugin_docker.models.remove_contexts import RemoveContexts as RemoveContexts
from setup_system_plugin_docker.types.program_configuration_context_name import (
    ContextName as ContextName,
)


def daemon_file(inputs: Daemon) -> tuple[Path, bytes]:
    root = user_paths().config_dir
    path = inside_home(root / "docker/daemon.json")
    typ = TypeAdapter(dict[str, JsonValue])
    data = typ.validate_json(capture_receipt(path).data) if path.exists() else {}
    options = data.setdefault("log-opts", {})
    if not isinstance(options, dict):
        raise ValueError("Docker daemon log options require manual review")
    data["log-driver"] = inputs.driver
    options.update({"max-size": f"{inputs.log_size_mib}m", "max-file": str(inputs.log_files)})
    return path, typ.dump_json(data, indent=2) + b"\n"


def context_cleanup(
    io: ThreadIO,
    executable: str,
    selection: RemoveContexts,
    inspect_host: Callable[[str], str | None],
) -> Plan:
    if len(set(selection.names)) != len(selection.names):
        raise ValueError("Select distinct client contexts")
    _, current = command(io, executable, "context", "show", capture=True)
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


def remove_contexts(
    io: ThreadIO, executable: str, plan: Plan, inspect_host: Callable[[str], str | None]
) -> Result:
    done: list[Resource] = []
    for r in plan.resources:
        current = inspect_host(r.identity)
        if current != r.before:
            return Result(outcome=Outcome.PARTIAL, message="Docker context changed", resources=done)
        rc, _ = command(io, executable, "context", "rm", r.identity)
        if rc or inspect_host(r.identity) is not None:
            return Result(
                outcome=Outcome.PARTIAL, message="Check the remaining contexts", resources=done
            )
        done.append(r.model_copy(update={"verified": True}))
    return Result(
        outcome=Outcome.CHANGED, message="Owned context removals verified", resources=done
    )
