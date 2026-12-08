"""Manage official Codex binaries, scoped configuration, and reviewed instructions."""

from __future__ import annotations

import shlex
import shutil
from pathlib import Path

from setup_system_foot_terminal import user_terminal
from setup_system_plugin_linux.files.file_publication import observe
from setup_system_plugin_linux.posix.commands import command

from setup_system.sdk.plugins import ActionCall, Inputs, Outcome, Plan, Result, bounded, run_sync
from setup_system_plugin_codex.configuration.settings import Settings
from setup_system_plugin_codex.models import SignIn

from . import release


def keyring_command(path: Path, *arguments: str) -> list[str]:
    return [str(path), "-c", 'cli_auth_credentials_store="keyring"', *arguments]


def login_binary() -> Path | None:
    path = release.binary()
    state = observe(path)
    return path if state and state.mode == 0o700 else None


def program() -> Path:
    path = shutil.which("codex")
    return Path(path) if path else release.binary()


@bounded
def check(call: ActionCall[Settings, Inputs]) -> Plan:
    path = program()
    if not path.is_file():
        return Plan(outcome=Outcome.BLOCKED, summary="Codex executable unavailable")
    rc, version = command(call.io, str(path), "--version", capture=True)
    return Plan(
        outcome=Outcome.NO_CHANGES if rc == 0 else Outcome.BLOCKED,
        summary="Codex CLI verified" if rc == 0 and version.strip() else "Version unavailable",
    )


@bounded
def login_plan(call: ActionCall[Settings, SignIn]) -> Plan:
    selected = login_binary()
    if not selected:
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary="Install the verified official release here or run codex login "
            "in the terminal of your separately trusted installation.",
        )
    rc, _ = command(call.io, *keyring_command(selected, "login", "status"), accepted=(0, 1, 4))
    if rc == 0:
        return Plan(outcome=Outcome.NO_CHANGES, summary="Native Codex sign-in is active")
    if not user_terminal.available():
        native_login = shlex.join(keyring_command(selected, "login"))
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary=f"Run {native_login} in a terminal. Then choose Account status.",
        )
    return Plan(
        summary="Sign into the verified Codex client using its system keyring",
        warnings=["Interactive Codex sessions must select the same keyring storage mode."],
    )


@bounded
def login(call: ActionCall[Settings, SignIn], plan: Plan) -> Result:
    path = login_binary()
    if not path:
        return Result(outcome=Outcome.BLOCKED, message="Codex release identity changed")
    rc = user_terminal.run_native(call.io, keyring_command(path, "login"))
    status, _ = command(call.io, *keyring_command(path, "login", "status"), accepted=(0, 1, 4))
    return Result(
        outcome=Outcome.CHANGED if rc == status == 0 else Outcome.NEEDS_USER_ACTION,
        message="Native Codex account verified"
        if rc == status == 0
        else "Check the account in the native Codex terminal",
    )


async def verify_login(call: ActionCall[Settings, SignIn], plan: Plan) -> Result:
    path = await run_sync(login_binary)
    if not path:
        return Result(outcome=Outcome.BLOCKED, message="Codex release identity changed")
    rc, _ = await run_sync(
        command, call.io, *keyring_command(path, "login", "status"), accepted=(0, 1, 4)
    )
    return Result(
        outcome=Outcome.COMPLETE if rc == 0 else Outcome.NEEDS_USER_ACTION,
        message="Native Codex account verified" if rc == 0 else "Check native sign-in",
    )


@bounded
def logout(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    managed = login_binary()
    argv = keyring_command(managed, "logout") if managed else [str(program()), "logout"]
    rc, _ = command(call.io, *argv)
    return Result(
        outcome=Outcome.UNKNOWN_OUTCOME if rc else Outcome.CHANGED,
        message="Check native Codex authentication after local logout",
    )


@bounded
def verify_logout(call: ActionCall[Settings, Inputs], plan: Plan) -> Result:
    return Result(
        outcome=Outcome.NEEDS_USER_ACTION,
        message="Run codex login status in the native terminal to confirm local logout",
    )


def account_guard(call: ActionCall[Settings, Inputs]) -> Plan | None:
    if not program().is_file():
        return Plan(outcome=Outcome.BLOCKED, summary="Install the official CLI first")
    managed = login_binary()
    argv = (
        keyring_command(managed, "login", "status")
        if managed
        else [str(program()), "login", "status"]
    )
    rc, _ = command(call.io, *argv, accepted=(0, 1, 4))
    if rc:
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary="Check native CLI authentication status",
        )
    return None


@bounded
def status_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    if blocked := account_guard(call):
        return blocked
    return Plan(outcome=Outcome.NO_CHANGES, summary="Native Codex login verified")


@bounded
def logout_plan(call: ActionCall[Settings, Inputs]) -> Plan:
    if blocked := account_guard(call):
        return blocked
    return Plan(
        summary="Sign out of this local Codex client",
        warnings=["Your other sessions and server tokens remain valid."],
    )
