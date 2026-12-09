"""Bind a normal-user Docker CLI launcher to a verified local Engine and context."""

from __future__ import annotations

import hashlib
import os
import pwd
import re
import stat
from pathlib import Path

import anyio
from pydantic import TypeAdapter
from setup_system_plugin_linux.files.publication import FilePublication
from setup_system_plugin_linux.files.user_storage import capture_receipt, inside_home
from setup_system_plugin_linux.posix.commands import command

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.paths import user_paths
from setup_system.sdk.plugins import Inputs, Outcome, Plan, PluginContext, Result
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.enums import DockerAction, EngineMode
from setup_system_plugin_docker.models.daemon_mode import DaemonMode as DaemonMode
from setup_system_plugin_docker.models.selection import Selection as Selection
from setup_system_plugin_docker.types.context_name import CONTEXT_NAME as CONTEXT_NAME

ENDPOINT_FORMAT = "{{.Endpoints.docker.Host}}"
ENGINE_FORMAT = "{{.ID}}"
OPTIONS_FORMAT = "{{json .SecurityOptions}}"


def endpoint(settings: Settings) -> str:
    return (
        f"unix://{settings.rootless_socket}"
        if settings.mode is EngineMode.ROOTLESS
        else f"unix://{settings.rootful_socket}"
    )


def socket_path(settings: Settings) -> Path:
    return (
        settings.rootless_socket
        if settings.mode is EngineMode.ROOTLESS
        else settings.rootful_socket
    )


def contexts(io: ThreadIO, settings: Settings, query: str) -> list[str] | None:
    _, output = command(
        io,
        str(settings.executable),
        "context",
        "ls",
        "--format",
        "{{.Name}}\t{{.DockerEndpoint}}",
        capture=True,
    )
    accepted = {endpoint(settings), f"unix://{socket_path(settings)}"}
    return [
        name
        for line in output.splitlines()
        for name, _, host in [line.partition("\t")]
        if host in accepted
        and re.fullmatch(CONTEXT_NAME, name)
        and query.casefold() in name.casefold()
    ] or None


def bootstrap(io: ThreadIO, settings: Settings) -> Plan:
    if settings.mode is EngineMode.ROOTFUL:
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary="Inspect docker.service with your administrator. Install Docker if its unit is "
            "missing, then review Start system service. Review local socket access separately.",
        )
    issues = []
    for name in ("newuidmap", "newgidmap"):
        if not os.access("/usr/bin/" + name, os.X_OK):
            issues.append(name)
    account = pwd.getpwuid(os.getuid()).pw_name
    for scope, flags in (("subuid", ()), ("subgid", ("-g",))):
        try:
            rc, output = command(
                io, "/usr/bin/getsubids", *flags, account, capture=True, accepted=(0, 1)
            )
        except OSError:
            rc, output = 1, ""
        if rc or not any(
            len(parts := line.split()) == 4 and parts[-1].isdecimal() and int(parts[-1]) >= 65536
            for line in output.splitlines()
        ):
            issues.append(f"65536 subordinate {scope} IDs")
    return Plan(
        outcome=Outcome.NEEDS_USER_ACTION,
        summary=(
            ("Ask your administrator to verify " + ", ".join(issues) + ". " if issues else "")
            + "Review the packaged dockerd-rootless-setuptool.sh install as your normal user. "
            "It can create a systemd unit and context. Start the user service separately and "
            "return here when its local socket is ready."
        ),
    )


class Launcher:
    def __init__(self, context: PluginContext | None, selection: Selection) -> None:
        self.context = context
        self.selection = selection

    @property
    def publication(self) -> FilePublication:
        return FilePublication(self.files, self.mode, False)

    def mode(self, path: Path) -> int:
        return 0o600

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        user = user_paths() if self.context is None else self.context.user
        selection = inside_home(user.config_dir / "setup-system/docker/selected-daemon.json")
        if selection.exists():
            Selection.model_validate_json(capture_receipt(selection).data)
        return {selection: self.selection.model_dump_json().encode()}


def inspect(
    io: ThreadIO, scope: PluginContext | None, settings: Settings, selection: DaemonMode
) -> Launcher | Plan:
    context = selection.context or (
        "default" if settings.mode is EngineMode.ROOTFUL else "rootless"
    )
    if not os.access(str(settings.executable), os.X_OK):
        return Plan(outcome=Outcome.NEEDS_USER_ACTION, summary="Install the Docker CLI first.")
    if not os.access(settings.systemctl, os.X_OK):
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION, summary="Verify the configured systemctl executable."
        )
    flags = ("--user",) if settings.mode is EngineMode.ROOTLESS else ()
    rc, service = command(
        io,
        str(settings.systemctl),
        *flags,
        "show",
        "docker.service",
        "--property=LoadState,ActiveState",
        capture=True,
        accepted=(0, 1),
    )
    if rc or "LoadState=loaded" not in service.splitlines():
        return bootstrap(io, settings)
    if "ActiveState=active" not in service.splitlines():
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary="Inspect docker.service and confirm its separate Start action first.",
        )
    socket = socket_path(settings)
    try:
        info = socket.lstat()
    except FileNotFoundError:
        return Plan(outcome=Outcome.NEEDS_USER_ACTION, summary=f"Check the missing socket {socket}")
    owner = os.getuid() if settings.mode is EngineMode.ROOTLESS else 0
    if (
        socket.resolve() != socket
        or not stat.S_ISSOCK(info.st_mode)
        or info.st_uid != owner
        or info.st_mode & 0o002
    ):
        return Plan(
            outcome=Outcome.BLOCKED, summary="Review the local socket type, owner and access"
        )
    rc, selected = command(
        io,
        str(settings.executable),
        "context",
        "inspect",
        context,
        "--format",
        ENDPOINT_FORMAT,
        capture=True,
        accepted=(0, 1),
    )
    host = selected.strip()
    if rc:
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary=f"Use Create context for {endpoint(settings)} and select its name here.",
        )
    if host not in {endpoint(settings), f"unix://{socket}"}:
        return Plan(
            outcome=Outcome.BLOCKED, summary="The context points to another Docker endpoint"
        )
    rc, data = command(
        io,
        str(settings.executable),
        "--host",
        host,
        "info",
        "--format",
        ENGINE_FORMAT + "\n" + OPTIONS_FORMAT,
        capture=True,
        accepted=(0, 1),
    )
    engine, _, raw = data.strip().partition("\n")
    if rc or not re.fullmatch(r"[A-Za-z0-9:-]{8,128}", engine):
        return Plan(
            outcome=Outcome.BLOCKED, summary="Docker could not verify the selected Engine ID"
        )
    try:
        options = TypeAdapter(list[str]).validate_json(raw)
    except ValueError:
        return Plan(
            outcome=Outcome.BLOCKED, summary="Docker returned unknown Engine security options"
        )
    if ("name=rootless" in options) != (settings.mode is EngineMode.ROOTLESS):
        return Plan(outcome=Outcome.BLOCKED, summary="The Engine reports a different daemon mode")
    return Launcher(scope, Selection(mode=settings.mode, context=context, host=host, engine=engine))


def prepare(
    io: ThreadIO, scope: PluginContext | None, settings: Settings, selection: DaemonMode
) -> Plan:
    found = inspect(io, scope, settings, selection)
    if isinstance(found, Plan):
        return found
    plan = found.publication.prepare(DockerAction.SETUP_MODE, settings, selection)
    if plan.outcome not in (Outcome.READY, Outcome.NO_CHANGES):
        return plan
    if any(row.permissions != found.mode(Path(row.identity)) for row in plan.resources):
        return Plan(outcome=Outcome.BLOCKED, summary="Review the Docker selection file permissions")
    selected = found.selection
    return plan.model_copy(
        update={
            "summary": f"Select {selected.mode} Engine {selected.engine} "
            f"using context {selected.context} at {selected.host} (docker.service active)",
            "warnings": ["Commands sent to the rootful socket have root-equivalent power."]
            if settings.mode is EngineMode.ROOTFUL
            else [],
        }
    )


def mutate(
    io: ThreadIO,
    scope: PluginContext | None,
    settings: Settings,
    selection: DaemonMode,
    plan: Plan,
) -> Result:
    found = inspect(io, scope, settings, selection)
    if isinstance(found, Plan) or plan.outcome != Outcome.READY:
        return Result(outcome=Outcome.BLOCKED, message="Docker service or context changed")
    return found.publication.mutate(DockerAction.SETUP_MODE, settings, selection, plan)


async def verify(
    io: ThreadIO,
    scope: PluginContext | None,
    settings: Settings,
    selection: DaemonMode,
    plan: Plan,
) -> Result:
    found = await anyio.to_thread.run_sync(inspect, io, scope, settings, selection)
    if isinstance(found, Launcher):
        desired = {
            str(path): hashlib.sha256(content).hexdigest()
            for path, content in found.files(DockerAction.SETUP_MODE, settings, selection).items()
        }
        if desired == {r.identity: r.after for r in plan.resources}:
            return await found.publication.verify(plan, settings, selection)
    return Result(
        outcome=Outcome.PARTIAL, message="Review the context selection and Engine identity"
    )


def reviewed_endpoint(io: ThreadIO, settings: Settings) -> str:
    selection = inside_home(user_paths().config_dir / "setup-system/docker/selected-daemon.json")
    if not selection.is_file():
        raise ValueError("Review and select a local Docker Engine before pruning")
    approved = Selection.model_validate_json(capture_receipt(selection).data)
    observed = inspect(io, None, settings, DaemonMode(context=approved.context))
    if not isinstance(observed, Launcher) or observed.selection != approved:
        raise ValueError("The reviewed Docker context or Engine identity differs")
    return approved.host
