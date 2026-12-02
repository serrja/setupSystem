"""Run one approved package-owned Ansible play with native terminal authentication."""

from __future__ import annotations

import base64
import hashlib
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, Protocol

from pydantic import JsonValue, TypeAdapter
from setup_system_sdk.adapters.posix.system_paths import protected
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.native_execution import TrustedExecution
from setup_system_sdk.contracts.operations import Plan, Result

from setup_plugin_debian.adapters.layout import (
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
    io: WorkerThreadIO,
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
    descriptor = Path("/etc/setup-system/executors") / (owner + ".json")
    protected(descriptor, directory=False)
    record = TrustedExecution.model_validate_json(descriptor.read_bytes())
    if record.authorization_method.value != method:
        raise ValueError("Native authorization method differs from the installed executor")
    manifest = record.manifest_path
    if (
        record.plugin_id != owner
        or manifest not in record.resources
        or not manifest.is_relative_to(INSTALLED / "plugins" / owner)
    ):
        raise ValueError("Native recipe manifest differs from its installed descriptor")
    protected(manifest, directory=False)
    source = manifest.parent / "resources" / recipe
    expected = record.resources.get(source)
    if expected is None:
        raise ValueError(f"Native recipe {recipe} is absent from the installed executor")
    require_installed_resource(io, source, source.relative_to(INSTALLED).as_posix())
    if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Native recipe {recipe} differs from the installed executor digest")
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
