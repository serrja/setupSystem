"""Dispatch a typed action to an installed, package-owned privilege recipe."""

from __future__ import annotations

import os
import pwd
import tomllib
from importlib import import_module
from pathlib import Path
from typing import Protocol, cast

import anyio
import typer
from pydantic import JsonValue
from setup_system_plugin_linux.authorization import NativeProcess

from setup_system.bootstrap import run_native
from setup_system.diagnostics import Redactor, present_error, secret_values
from setup_system.infrastructure.http import download_session
from setup_system.sdk.access import NativeAction, Permission
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.paths import using_user_paths
from setup_system.sdk.plugins import Inputs, Outcome, Plan, Plugin
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_debian.adapters import apt
from setup_system_plugin_debian.adapters.layout import INSTALLED, require_installed_resource
from setup_system_plugin_debian.cleanup_provider import cleanup_request, run_cleanup
from setup_system_plugin_debian.models import PackageRequest
from setup_system_plugin_debian.providers import proposal

cli = typer.Typer(add_completion=False, pretty_exceptions_enable=False)
_LIMIT = 1024 * 1024


class Action(Protocol):
    def __call__(
        self,
        io: ThreadIO,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
    ) -> None: ...


def launch(io: ThreadIO, request: NativeAction) -> None:
    step = request.step
    uid = os.getuid()
    if (
        uid == 0
        or uid != os.geteuid()
        or Path(pwd.getpwuid(uid).pw_dir).resolve() != request.user.home.resolve()
        or Permission.ROOT not in step.permissions
    ):
        raise PermissionError("The authorization request does not match the current account")
    with using_user_paths(request.user):
        _launch_verified(io, request)


def _launch_verified(io: ThreadIO, request: NativeAction) -> None:
    step = request.step
    relative = "executors.toml"
    configuration = INSTALLED / relative
    require_installed_resource(io, configuration, relative)
    grants = tomllib.loads(configuration.read_text(encoding="utf-8"))
    if step.handler not in grants["handlers"].get(step.plugin_id, ()):
        raise PermissionError("This action has no protected system execution route")
    plan = step.proposal()
    if plan.outcome is Outcome.NO_CHANGES:
        return
    if plan.outcome is not Outcome.READY:
        raise ValueError("The action is not ready to apply")

    if step.capability == "system.package-cleanup":
        if step.handler != "package-cleanup" or step.plugin_id != "debian":
            raise ValueError("Invalid package cleanup route")
        selected = cleanup_request(step.payload)
        if request.plugin_id != selected.consumer or request.action_id != selected.action:
            raise ValueError("Cleanup request differs from the reviewed action")
        run_cleanup(io, selected, plan)
    elif step.capability == "system.packages":
        if step.handler != "packages" or step.plugin_id != "debian":
            raise ValueError("Invalid Debian package route")
        package = PackageRequest.model_validate(step.payload)
        if (
            package.consumer != request.plugin_id
            or request.action_id != package.action
            or package.evidence is not None
            or package.inventory
            or proposal(io, package) != plan
        ):
            raise ValueError("The package action or its reviewed facts changed")
        apt.apply_packages(io, package.consumer, package.action, plan)
    else:
        if step.plugin_id != request.plugin_id or step.handler != request.action_id:
            raise ValueError("This permission applies only to the reviewed local action")
        binding = grants["implementation"][step.plugin_id]
        module, name = binding["entry_point"].split(":")
        factory_module = binding["package"] + ".definition"
        factory = cast(Plugin, import_module(factory_module).definition)
        definition = factory(None)
        action = definition.registry[step.handler]
        if not step.permissions <= set(action.metadata.permissions):
            raise PermissionError("The request exceeds the installed action's permission")
        call = getattr(import_module(module), name)
        if binding.get("interface") == "step":
            call(io, request, step)
        else:
            settings = definition.settings_model.model_validate(step.payload["settings"])
            inputs = action.validate(cast("dict[str, JsonValue]", step.payload["inputs"]))
            cast(Action, call)(io, request.action_id, settings, inputs, plan)


@cli.command()
def execute(path: Path) -> None:
    request: NativeAction | None = None
    try:
        # The launcher is still the normal user. Only a fixed installed recipe may become root.
        if not path.is_absolute():
            raise ValueError("Expected an absolute request file")
        with path.open("rb") as stream:
            raw = stream.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise ValueError("System action request exceeds the limit")
        request = NativeAction.model_validate_json(raw)

        async def run(approved: NativeAction) -> None:
            async with download_session() as downloads:
                await run_native(lambda io: launch(io, approved), NativeProcess(), downloads)

        anyio.run(run, request)
    except Exception as error:
        secrets = () if request is None else secret_values(request.step.payload)
        typer.echo(present_error(error, Redactor(secrets)).text, err=True)
        raise typer.Exit(1) from None


if __name__ == "__main__":
    cli()
