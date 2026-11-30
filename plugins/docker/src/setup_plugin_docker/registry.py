"""Observe registry credential presence without exposing passwords or access tokens."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import Field, TypeAdapter
from setup_system_foot_terminal import user_terminal
from setup_system_sdk.adapters.posix.commands import command
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.operations.files.user_storage import inside_home

from setup_plugin_docker.enums import CredentialState

DOCKER = Path("/usr/bin/docker")


class Location(Inputs):
    helper: str = Field(max_length=128)
    inline: bool


class Registry(Inputs):
    host: str = Field(
        description="Choose the endpoint for this local Docker context.",
        default="docker.io",
        max_length=253,
        pattern=r"^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z0-9-]+(:[0-9]{1,5})?$",
    )


class SignIn(Registry):
    """Read back the credential helper for the server selected at confirmation."""


def store(io: WorkerThreadIO, registry: Registry) -> tuple[str, CredentialState]:
    path = inside_home(Path.home() / ".docker/config.json")
    if not path.exists():
        return "", CredentialState.MANUAL
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("Docker client settings exceed the inspection limit")
    # jq returns only the helper identity and a boolean. Secret field values remain in its process.
    key = registry.host if registry.host != "docker.io" else "https://index.docker.io/v1/"
    selector = (
        '{helper:(.credHelpers[$key] // .credsStore // ""),'
        "inline:([.auths[$host],.auths[$key]] | any(. != null and "
        '((.auth // .identitytoken // .registrytoken // "") | length > 0)))}'
    )
    rc, data = command(
        io,
        "/usr/bin/jq",
        "-ce",
        "--arg",
        "host",
        registry.host,
        "--arg",
        "key",
        key,
        selector,
        str(path),
        capture=True,
    )
    if rc:
        raise ValueError("Cannot identify the Docker registry credential store")
    location = Location.model_validate_json(data)
    if location.helper not in {"secretservice", "pass"} or location.inline:
        return "", CredentialState.MANUAL
    try:
        rc, stored = command(
            io,
            "/usr/bin/docker-credential-" + location.helper,
            "list",
            capture=True,
            accepted=(0, 1),
        )
    except FileNotFoundError:
        return "", CredentialState.MANUAL
    if rc:
        return "", CredentialState.MANUAL
    entries = TypeAdapter(dict[str, str]).validate_json(stored)
    return location.helper, CredentialState.PRESENT if key in entries else CredentialState.ABSENT


def presence(io: WorkerThreadIO, registry: Registry) -> CredentialState:
    return store(io, registry)[1]


def login_plan(
    io: WorkerThreadIO,
    inputs: SignIn,
    inventory: tuple[str, CredentialState] | None = None,
) -> Plan:
    helper, state = inventory if inventory is not None else store(io, inputs)
    if state == CredentialState.MANUAL:
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary="Configure a working pass or secretservice credential helper for "
            f"{inputs.host} and move any inline credentials to it before signing in.",
        )
    if state == CredentialState.PRESENT:
        return Plan(
            outcome=Outcome.NO_CHANGES,
            summary="Local registry credential exists. Sign out before choosing another account.",
        )
    if not user_terminal.available() or not DOCKER.is_file():
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary=f"Use the official docker login {inputs.host} in a terminal with the "
            f"configured {helper} credential helper.",
        )
    return Plan(summary=f"Sign into {inputs.host} with Docker using the {helper} credential helper")


def login(io: WorkerThreadIO, inputs: SignIn, plan: Plan) -> Result:
    helper, state = store(io, inputs)
    if (
        not helper
        or state == CredentialState.MANUAL
        or login_plan(io, inputs, (helper, state)) != plan
    ):
        return Result(outcome=Outcome.BLOCKED, message="The reviewed credential helper changed")
    # Docker only sees the reviewed store, even if its usual config changes during sign-in.
    with TemporaryDirectory(prefix="setup-system-docker-login-") as directory:
        config = Path(directory) / "config.json"
        config.write_text(json.dumps({"credsStore": helper}), encoding="utf-8")
        argv = [str(DOCKER), "--config", directory, "login"]
        if inputs.host != "docker.io":
            argv.append(inputs.host)
        rc = user_terminal.run_native(io, argv)
    actual_helper, observed = store(io, inputs)
    ok = rc == 0 and actual_helper == helper and observed == CredentialState.PRESENT
    return Result(
        outcome=Outcome.CHANGED if ok else Outcome.NEEDS_USER_ACTION,
        message="Docker authenticated and the selected registry has a stored credential"
        if ok
        else "Review the native Docker sign-in and its credential helper",
    )
