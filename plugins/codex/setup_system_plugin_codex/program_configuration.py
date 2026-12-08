"""Manage official Codex binaries, scoped configuration, and reviewed instructions."""

from __future__ import annotations

import hashlib
import os
import tomllib
from collections.abc import Callable
from pathlib import Path

import tomlkit
from setup_system_plugin_linux.files.managed_text import managed_block
from setup_system_plugin_linux.files.publication import FilePublication
from setup_system_plugin_linux.files.user_storage import (
    capture_receipt,
    checked_directory,
    inside_home,
)

from setup_system.sdk.paths import user_paths
from setup_system.sdk.plugins import ActionCall, Outcome, Plan, Result, bounded
from setup_system_plugin_codex.account import program
from setup_system_plugin_codex.configuration.settings import Settings
from setup_system_plugin_codex.models import McpServer, PolicySource, Project

from . import client


def original(path: Path) -> bytes:
    inside_home(path)
    return capture_receipt(path).data if path.exists() else b""


def paths(inputs: Project) -> tuple[Path, Path]:
    if inputs.project:
        project = checked_directory(inside_home(inputs.project))
        if not (project / ".git").is_dir() or (project / ".git").is_symlink():
            raise ValueError("Select an existing Git checkout")
        config = project / ".codex"
        instructions = project
    else:
        config = inside_home(Path(os.environ.get("CODEX_HOME", user_paths().home / ".codex")))
        if config == user_paths().home:
            raise ValueError("Select a dedicated Codex configuration directory")
        instructions = config
    path = config / "config.toml"
    return path, instructions


def mcp_file(call: ActionCall[Settings, McpServer]) -> dict[Path, bytes]:
    inputs = call.inputs
    path, _ = paths(inputs)
    parsed = tomlkit.parse(original(path).decode())
    servers = parsed.setdefault("mcp_servers", tomlkit.table())
    if not isinstance(servers, dict):
        raise ValueError("Existing MCP server configuration requires review")
    entry = servers.setdefault(inputs.name, tomlkit.table())
    if (
        not isinstance(entry, dict)
        or set(entry) - {"url", "enabled"}
        or entry.get("url", str(inputs.url)) != str(inputs.url)
    ):
        raise ValueError("An existing server identity or credentials require native review")
    entry.update({"url": str(inputs.url), "enabled": inputs.enable})
    return {path: tomlkit.dumps(parsed).encode()}


def project_files(call: ActionCall[Settings, Project]) -> dict[Path, bytes]:
    settings = call.settings
    path, instructions = paths(call.inputs)
    parsed = tomlkit.parse(original(path).decode())
    named = "default_permissions" in parsed or "permissions" in parsed
    if settings.permission.startswith(":"):
        if "sandbox_workspace_write" in parsed:
            raise ValueError(
                "Review existing workspace permissions before switching to a named profile"
            )
        parsed.pop("sandbox_mode", None)
        parsed["default_permissions"] = settings.permission
    elif settings.permission != "inherit":
        if named:
            raise ValueError("Review the existing named profile before changing sandbox mode")
        parsed["sandbox_mode"] = settings.permission
    elif not named:
        parsed.setdefault("sandbox_mode", "workspace-write")
    if settings.approval != "inherit":
        parsed["approval_policy"] = settings.approval
    else:
        parsed.setdefault("approval_policy", "on-request")
    if settings.model:
        parsed["model"] = settings.model
    if settings.effort:
        parsed["model_reasoning_effort"] = settings.effort
    desired = {path: tomlkit.dumps(parsed).encode()}
    if settings.instructions:
        folder = Path(__file__).parent / "resources"
        policy = (folder / "engineering.md").read_bytes()
        lock = PolicySource.model_validate(tomllib.loads((folder / "rules.toml").read_text()))
        if hashlib.sha256(policy).hexdigest() != lock.sha256:
            raise ValueError("Engineering rules differ from the reviewed source")
        rule = instructions / "AGENTS.override.md"
        if not original(rule).strip():
            rule = instructions / "AGENTS.md"
        url = f"https://github.com/{lock.repository}/blob/{lock.commit}/{lock.document}"
        body = policy.decode().rstrip() + f"\n\n[Reviewed engineering instructions]({url})"
        desired[rule] = managed_block(original(rule).decode(), body).encode()
    return desired


class ClientFiles[I: Project]:
    def __init__(self, render: Callable[[ActionCall[Settings, I]], dict[Path, bytes]]) -> None:
        self.render = render

    def publication(self, call: ActionCall[Settings, I]) -> FilePublication:
        return FilePublication(
            lambda _action, _s, _i: self.render(call), lambda _path: 0o600, False
        )

    async def plan(self, call: ActionCall[Settings, I]) -> Plan:
        return await self.publication(call).plan(
            call.action_id, call.settings, call.inputs, call.context
        )

    @bounded
    def execute(self, call: ActionCall[Settings, I], plan: Plan) -> Result:
        return self.publication(call).mutate(call.action_id, call.settings, call.inputs, plan)

    async def verify(self, call: ActionCall[Settings, I], plan: Plan) -> Result:
        return await self.publication(call).verify(plan, call.settings, call.inputs, call.context)


project = ClientFiles[Project](project_files)
mcp = ClientFiles[McpServer](mcp_file)


async def project_plan(call: ActionCall[Settings, Project]) -> Plan:
    settings = call.settings
    if settings.model or settings.effort:
        available = await client.models(call.io, program())
        model = settings.model
        if (
            available is None
            or model is None
            or model not in available
            or (settings.effort and settings.effort not in available[model])
        ):
            return Plan(
                outcome=Outcome.BLOCKED,
                summary="Model or reasoning effort unavailable for the current client and account",
            )
    return await project.plan(call)


async def mcp_plan(call: ActionCall[Settings, McpServer]) -> Plan:
    plan = await mcp.plan(call)
    return plan.model_copy(
        update={
            "warnings": [
                f"Review {call.inputs.url.host} before enabling its tools. "
                "Use native credential storage."
            ]
        }
    )
