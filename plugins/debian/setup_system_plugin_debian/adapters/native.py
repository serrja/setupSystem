"""Run one approved package-owned Ansible play with native terminal authentication."""

from __future__ import annotations

import base64
import os
import re
from tempfile import TemporaryDirectory
from typing import Literal, Protocol

from pydantic import JsonValue, TypeAdapter

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import Inputs, Plan, Result
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_debian.adapters.layout import (
    INSTALLED,
    NATIVE_ANSIBLE,
    NATIVE_PYTHON,
    require_installed_resource,
)

_LIMIT = 262144
_EXTRA = TypeAdapter(dict[str, JsonValue])


class PrivilegedChange(Protocol):
    def __call__(
        self, action_id: str, settings: PluginSettings, inputs: Inputs, plan: Plan
    ) -> Result | None: ...


def public_parameters(extra: dict[str, JsonValue]) -> str:
    """Encode the non-secret plan as one bounded, immutable Ansible argument."""
    content = _EXTRA.dump_json(extra)
    if len(content) > 65536:
        raise ValueError("Ansible parameters exceed the supported size.")
    # Ansible trusts extra variables as templates. Only the fixed raw adapter
    # decodes these bytes, in the input pipe of the installed native helper.
    return "setup_system_payload=" + base64.b64encode(content).decode("ascii")


def run_native_play(
    io: ThreadIO,
    plugin_id: str,
    playbook: str,
    extra: dict[str, JsonValue],
    method: Literal["su", "sudo"],
) -> None:
    """Authenticate in the caller's PTY and isolate the public Ansible environment."""
    if os.geteuid() == 0 or not os.isatty(0):
        raise ValueError("A normal-user authorization terminal is required.")
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", plugin_id) or (
        playbook not in {"@apt", "@cleanup"} and not re.fullmatch(r"[a-z][a-z0-9_]*\.yml", playbook)
    ):
        raise ValueError("Invalid protected plugin playbook identity.")
    owner = "debian" if playbook in {"@apt", "@cleanup"} else plugin_id
    recipe = {"@apt": "apt.yml", "@cleanup": "cleanup.yml"}.get(playbook, playbook)
    if method != "sudo" or owner not in {"debian", "greeter", "plymouth", "regional", "snap"}:
        raise ValueError("This play has no installed authorization route")
    relative = f"plugins/{owner}/setup_system_plugin_{owner}/resources/{recipe}"
    source = INSTALLED / relative
    require_installed_resource(io, source, relative)
    with TemporaryDirectory(prefix="setup-system-ansible-") as stage:
        io.command(
            [
                str(NATIVE_PYTHON),
                "-I",
                "-B",
                str(NATIVE_ANSIBLE),
                "-i",
                "localhost,",
                "-c",
                "local",
                "--become-method",
                method,
                "--ask-become-pass",
                "--extra-vars",
                public_parameters(extra),
                str(source),
            ],
            cwd=INSTALLED,
            env={
                "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
                "HOME": stage,
                "LANG": "C.UTF-8",
                "LC_ALL": "C.UTF-8",
                "ANSIBLE_CONFIG": str(INSTALLED / "ansible.cfg"),
                "ANSIBLE_HOME": stage + "/ansible",
                "ANSIBLE_LOCAL_TEMP": stage + "/local",
                "ANSIBLE_REMOTE_TEMP": stage + "/remote",
                "ANSIBLE_NOCOLOR": "1",
                "ANSIBLE_NOCOWS": "1",
            },
            foreground=True,
            stdin=0,
            output_fd=1,
            check=True,
        )
