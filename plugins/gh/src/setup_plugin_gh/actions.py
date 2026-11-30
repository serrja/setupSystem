"""Manage the GitHub CLI and explicitly selected account operations."""

from importlib.resources import files as package_files
from pathlib import Path

from pydantic import Field
from setup_system_foot_terminal import user_terminal
from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.posix.commands import command
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.runtime.bindings import ActionCall, bounded
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.services import ActionServices

from setup_plugin_gh import accounts
from setup_plugin_gh.enums import LoginState
from setup_plugin_gh.models import Settings

GH = Path("/usr/bin/gh")


class Account(accounts.Selection):
    host: str = Field(
        description="Choose the hosting service for this account operation.",
        default="github.com",
        max_length=253,
        title="Hosting service",
        json_schema_extra={"ui": {"choice_provider": "hosts"}},
    )
    account: accounts.AccountName = Field(
        description="Select the account whose session or resources this action will inspect.",
        title="Local hosting account",
        json_schema_extra={"ui": {"choice_provider": "accounts"}},
    )


class SignIn(accounts.Selection):
    """Read back the account selected for the native browser flow."""


def unlocked_store(
    io: WorkerThreadIO,
) -> bool:
    try:
        rc, locked = command(
            io,
            "/usr/bin/gdbus",
            "call",
            "--session",
            "--dest",
            "org.freedesktop.secrets",
            "--object-path",
            "/org/freedesktop/secrets/aliases/default",
            "--method",
            "org.freedesktop.DBus.Properties.Get",
            "org.freedesktop.Secret.Collection",
            "Locked",
            capture=True,
            accepted=(0, 1, 4),
        )
    except FileNotFoundError:
        return False
    return rc == 0 and locked.strip() == "(<false>,)"


STORE_REVIEW = "Account verified. Run gh auth status to check its displayed credential source."


def observed_login(
    io: WorkerThreadIO,
    inputs: accounts.Selection,
) -> LoginState:
    rc, help_text = command(
        io, str(GH), "auth", "status", "--help", capture=True, accepted=(0, 1, 4)
    )
    flags = help_text.split()
    if rc or "--json" not in flags:
        # The stable Debian client exposes account identity through the public user API.
        rc, name = command(
            io,
            str(GH),
            "api",
            "--hostname",
            inputs.host,
            "user",
            "--jq",
            ".login",
            capture=True,
            accepted=(0, 1, 4),
        )
        if not rc and name.strip().casefold() == inputs.account.casefold():
            return LoginState.REVIEW_STORAGE
        return LoginState.DIFFERENT
    probe = [str(GH), "auth", "status", "--active", "--hostname", inputs.host]
    if "--no-refresh" in flags:
        probe.append("--no-refresh")
    rc, fields = command(
        io,
        *probe,
        "--json",
        "hosts",
        "--jq",
        '.hosts[][] | select(.active and .state == "success") '
        '| [.login, (.tokenSource == "keyring")] | @tsv',
        capture=True,
        accepted=(0, 1, 4),
    )
    account, _, secure = fields.strip().partition("\t")
    if rc or account.casefold() != inputs.account.casefold():
        return LoginState.DIFFERENT
    return LoginState.VERIFIED if secure == "true" else LoginState.REVIEW_STORAGE


def sign_in(io: WorkerThreadIO, inputs: accounts.Selection) -> Result:
    rc = user_terminal.run_native(
        io, [str(GH), "auth", "login", "--web", "--skip-ssh-key", "--hostname", inputs.host]
    )
    observed = observed_login(io, inputs)
    if observed == LoginState.REVIEW_STORAGE:
        return Result(outcome=Outcome.NEEDS_USER_ACTION, message=STORE_REVIEW)
    active = observed == LoginState.VERIFIED
    return Result(
        outcome=Outcome.CHANGED if rc == 0 and active else Outcome.NEEDS_USER_ACTION,
        message=(
            "Selected GitHub account is active"
            if rc == 0 and active
            else "Check gh auth status for the selected account and its credential source"
        ),
    )


def sign_out(io: WorkerThreadIO, inputs: accounts.Selection) -> Result:
    selected = accounts.selected_name(accounts.local_names(inputs.host), inputs)
    if not selected or not accounts.selector_supported(io):
        return Result(outcome=Outcome.BLOCKED, message="The selected account or CLI changed")
    rc, _ = command(io, str(GH), "auth", "logout", "--hostname", inputs.host, "--user", selected)
    return Result(
        outcome=Outcome.UNKNOWN_OUTCOME if rc else Outcome.CHANGED,
        message="Check the selected GitHub CLI account",
    )


class PluginActions(ActionServices):
    executable = str(GH)
    package_folder = Path(str(package_files("setup_plugin_gh").joinpath("resources")))

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str]:
        if not isinstance(settings, Settings):
            return []
        hosts = sorted({"github.com", settings.enterprise_host} - {""})
        if provider == "hosts":
            return [host for host in hosts if query.casefold() in host]
        if provider != "accounts":
            return []
        names: set[str] = set()
        for host in hosts:
            names.update(await run_sync(accounts.local_names, host))
        return [name for name in sorted(names) if query.casefold() in name.casefold()][:128]


def account_guard(settings: Settings, inputs: accounts.Selection) -> Plan | None:
    if inputs.host not in {"github.com", settings.enterprise_host}:
        return Plan(outcome=Outcome.BLOCKED, summary="Approve this enterprise host first")
    if not GH.is_file():
        return Plan(outcome=Outcome.BLOCKED, summary="Install the official GitHub CLI first")
    return None


@bounded
def login_plan(call: ActionCall[Settings, SignIn]) -> Plan:
    inputs = call.inputs
    if blocked := account_guard(call.settings, inputs):
        return blocked
    observed = observed_login(call.io, inputs)
    if observed == LoginState.REVIEW_STORAGE:
        return Plan(outcome=Outcome.NEEDS_USER_ACTION, summary=STORE_REVIEW)
    if observed == LoginState.VERIFIED:
        return Plan(outcome=Outcome.NO_CHANGES, summary="Selected GitHub account is active")
    if not unlocked_store(call.io):
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary="Unlock the default Secret Service collection before signing in.",
        )
    if not user_terminal.available():
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary=(
                f"Run gh auth login --web --skip-ssh-key --hostname {inputs.host} "
                f"in your terminal. Choose {inputs.account} in the browser."
            ),
        )
    return Plan(
        summary=f"Sign into {inputs.host} as {inputs.account} in GitHub CLI",
        warnings=[
            "GitHub CLI may write its token to hosts.yml if the keyring fails during "
            "sign-in. The action checks the credential source when the terminal closes."
        ],
    )


@bounded
def logout_plan(call: ActionCall[Settings, Account]) -> Plan:
    return account_guard(call.settings, call.inputs) or accounts.prepare(
        call.io, call.inputs, logout=True
    )


@bounded
def status_plan(call: ActionCall[Settings, Account]) -> Plan:
    return account_guard(call.settings, call.inputs) or accounts.prepare(
        call.io, call.inputs, logout=False
    )


@bounded
def login(call: ActionCall[Settings, SignIn], plan: Plan) -> Result:
    return sign_in(call.io, call.inputs)


@bounded
def logout(call: ActionCall[Settings, Account], plan: Plan) -> Result:
    return sign_out(call.io, call.inputs)


@bounded
def verify_login(call: ActionCall[Settings, SignIn], plan: Plan) -> Result:
    observed = observed_login(call.io, call.inputs)
    if observed == LoginState.REVIEW_STORAGE:
        return Result(outcome=Outcome.NEEDS_USER_ACTION, message=STORE_REVIEW)
    active = observed == LoginState.VERIFIED
    return Result(
        outcome=Outcome.COMPLETE if active else Outcome.NEEDS_USER_ACTION,
        message="Selected GitHub account is active" if active else "Check the active account",
    )


@bounded
def verify_logout(call: ActionCall[Settings, Account], plan: Plan) -> Result:
    return accounts.verify_logout(call.io, call.inputs)
