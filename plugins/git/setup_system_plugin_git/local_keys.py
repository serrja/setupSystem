"""Create an encrypted OpenSSH identity through the native graphical passphrase prompt."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
from pathlib import Path

from setup_system_plugin_linux.files.file_publication import move_new
from setup_system_plugin_linux.files.recorded_tree import Entry, record_tree, remove_recorded
from setup_system_plugin_linux.files.user_storage import (
    checked_directory,
    inside_home,
    private_directory,
    safe_file,
)
from setup_system_plugin_linux.posix.environment import session_environment
from setup_system_plugin_linux.posix.system_paths import protected

from setup_system.sdk.paths import user_paths
from setup_system.sdk.plugins import Outcome, Plan, Resource, ResourceOwnership, Result
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_git.configuration.settings import Settings
from setup_system_plugin_git.enums import GitResource
from setup_system_plugin_git.keys import public_material
from setup_system_plugin_git.models.generate import Generate as Generate
from setup_system_plugin_git.models.remove_local import RemoveLocal as RemoveLocal

ASKPASS = Path("/usr/lib/openssh/gnome-ssh-askpass")

MARKER = ".setup-system-key-removal.json"
KEY = "id_ed25519"
PUBLIC = KEY + ".pub"
KINDS = {KEY: GitResource.PRIVATE_KEY, PUBLIC: GitResource.PUBLIC_KEY}


def directory() -> Path:
    return checked_directory(inside_home(user_paths().home / ".ssh/setup-system"))


def native_dialog(io: ThreadIO, settings: Settings) -> bool:
    env = session_environment(())
    if not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")) or not os.access(ASKPASS, os.X_OK):
        return False
    protected(ASKPASS, directory=False)
    protected(settings.keygen_executable, directory=False)
    return True


def template(path: Path) -> list[Resource]:
    return [
        Resource(
            kind=kind,
            identity=str(path / name),
            ownership=ResourceOwnership.CREATED,
            cleanup=True,
            permissions=0o600 if name == KEY else 0o644,
        )
        for name, kind in KINDS.items()
    ]


def observed(io: ThreadIO, path: Path, rows: list[Resource]) -> list[Resource]:
    checked_directory(path)
    if stat.S_IMODE(path.stat().st_mode) != 0o700 or set(path.iterdir()) != {
        path / KEY,
        path / PUBLIC,
    }:
        raise ValueError("The SSH key directory contains unexpected permissions or files")
    return [
        row.model_copy(
            update={
                "after": key_entry(io, path / Path(row.identity).name, row.permissions)[0],
                "verified": True,
            }
        )
        for row in rows
    ]


def key_entry(io: ThreadIO, target: Path, permissions: int | None) -> tuple[str, Entry]:
    safe_file(target, os.getuid())
    info = target.lstat()
    if stat.S_IMODE(info.st_mode) != permissions or info.st_size > 16384:
        raise ValueError("The SSH key file changed its mode or size")
    if target.name == PUBLIC:
        data = target.read_bytes()
        key, fingerprint = public_material(data)
        if not key.startswith("ssh-ed25519 "):
            raise ValueError("The generated SSH key type differs")
        digest = fingerprint + " " + hashlib.sha256(data).hexdigest()
    else:
        # Only the digest of the private key crosses the native process boundary.
        result = io.command(
            ["/usr/bin/sha256sum", "--", str(target)],
            timeout=5,
            max_output_bytes=4096,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
            stdin=subprocess.DEVNULL,
        )
        digest = result.stdout.partition(" ")[0]
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Cannot fingerprint the private key file")
    current = target.lstat()
    if not os.path.samestat(info, current) or current.st_ctime_ns != info.st_ctime_ns:
        raise ValueError("The SSH key changed during readback")
    return digest, (info.st_dev, info.st_ino, info.st_mode, digest.rsplit(" ", 1)[-1])


def staging(path: Path) -> Path:
    return path.with_name(".generate-" + path.name)


def interrupted(path: Path) -> str:
    return (
        f"Inspect the unpublished key directory {staging(path)}. Keep it private. "
        "Verify the public fingerprint in OpenSSH, then move the directory to a private "
        "location you control before retrying this name."
    )


def generate_plan(io: ThreadIO, settings: Settings, request: Generate) -> Plan:
    path = directory() / request.name
    if os.path.lexists(staging(path)):
        return Plan(outcome=Outcome.NEEDS_USER_ACTION, summary=interrupted(path))
    if os.path.lexists(path):
        return Plan(
            outcome=Outcome.BLOCKED, summary="The key name is already in use. Choose a new name."
        )
    if not native_dialog(io, settings):
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary=(
                "Run ssh-keygen -t ed25519 in your terminal. Choose a new filename and enter its "
                "passphrase there. Return to Upload public SSH key and select the .pub file. "
                "Managed creation needs a graphical session and Debian ssh-askpass-gnome."
            ),
        )
    return Plan(
        summary=f"Create an encrypted Ed25519 key in {path}",
        resources=template(path),
        warnings=[
            f"OpenSSH prepares the unpublished key in {staging(path)}.",
            "Enter a nonempty passphrase directly in the OpenSSH dialog. No key is uploaded.",
        ],
    )


def generate(io: ThreadIO, settings: Settings, request: Generate, plan: Plan) -> Result:
    path = directory() / request.name
    if generate_plan(io, settings, request) != plan or plan.outcome != Outcome.READY:
        return Result(outcome=Outcome.BLOCKED, message="SSH key destination or prompt changed")
    stage = staging(path)
    with private_directory(path.parent) as parent:
        try:
            os.mkdir(stage.name, 0o700, dir_fd=parent)
        except FileExistsError:
            return Result(outcome=Outcome.NEEDS_USER_ACTION, message=interrupted(path))
        os.fsync(parent)
    with private_directory(stage, create=False) as opened:
        created_dir = os.fstat(opened)
        env = session_environment(())
        env.update(SSH_ASKPASS=str(ASKPASS), SSH_ASKPASS_REQUIRE="force")
        created = io.command(
            [str(settings.keygen_executable), "-q", "-t", "ed25519", "-f", KEY, "-C", request.name],
            cwd=str(stage),
            env=env,
            stdin=subprocess.DEVNULL,
            private_stdout=True,
            check=False,
            timeout=120,
        )
        if created.returncode or not (stage / PUBLIC).is_file():
            return Result(outcome=Outcome.NEEDS_USER_ACTION, message=interrupted(path))
        empty = io.command(
            [str(settings.keygen_executable), "-y", "-P", "", "-f", KEY],
            cwd=str(stage),
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
            stdin=subprocess.DEVNULL,
            private_stdout=True,
            timeout=5,
            check=False,
        )
        if empty.returncode == 0:
            return Result(
                outcome=Outcome.BLOCKED,
                message=(
                    "OpenSSH rejected the empty passphrase for managed use. "
                    "The unpublished private key may be unencrypted. " + interrupted(path)
                ),
            )
        if not os.path.samestat(created_dir, stage.lstat()):
            return Result(outcome=Outcome.UNKNOWN_OUTCOME, message=interrupted(path))
        safe_file(stage / PUBLIC, os.getuid())
        with os.fdopen(
            os.open(PUBLIC, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=opened), "rb"
        ) as public:
            if not public_material(public.read(16385))[0].startswith("ssh-ed25519 "):
                raise ValueError("Unexpected generated public key")
            os.fchmod(public.fileno(), 0o644)
        rows = observed(io, stage, plan.resources)
        if not os.path.samestat(created_dir, stage.lstat()):
            return Result(outcome=Outcome.UNKNOWN_OUTCOME, message=interrupted(path))
        move_new(stage, path)
        if (
            not os.path.samestat(created_dir, path.lstat())
            or observed(io, path, plan.resources) != rows
        ):
            return Result(outcome=Outcome.PARTIAL, message="Review the changed SSH identity")
        return Result(
            outcome=Outcome.CHANGED,
            message="OpenSSH created the selected encrypted key",
            resources=rows,
        )


def verify_generation(io: ThreadIO, request: Generate, plan: Plan) -> Result:
    path = directory() / request.name
    if os.path.lexists(staging(path)):
        return Result(outcome=Outcome.NEEDS_USER_ACTION, message=interrupted(path))
    if not os.path.lexists(path) and plan.resources == template(path):
        return Result(
            outcome=Outcome.CANCELLED,
            message="Both confirmed destinations and the key staging directory are empty.",
            resources=[
                r.model_copy(update={"verified": True, "permissions": None}) for r in plan.resources
            ],
        )
    try:
        rows = observed(io, path, plan.resources)
    except (OSError, ValueError):
        return Result(
            outcome=Outcome.PARTIAL, message="Inspect the incomplete or changed SSH key directory."
        )
    if any(
        expected.after is not None and expected.after != actual.after
        for expected, actual in zip(plan.resources, rows, strict=True)
    ):
        return Result(
            outcome=Outcome.PARTIAL,
            message="The generated SSH fingerprints differ from native evidence.",
        )
    return Result.observed(
        outcome=Outcome.COMPLETE, message="Verified the generated OpenSSH key pair", resources=rows
    )


def removal_plan(io: ThreadIO, request: RemoveLocal) -> Plan:
    path = directory() / request.name
    if not os.path.lexists(path):
        return Plan(outcome=Outcome.NO_CHANGES, summary="The selected key pair is absent")
    rows = observed(io, path, template(path))
    return Plan(
        summary=f"Delete the reviewed OpenSSH key pair in {path}",
        resources=[
            row.model_copy(
                update={
                    "effect": "remove",
                    "before": row.after,
                    "after": None,
                    "verified": False,
                    "ownership": ResourceOwnership.PREEXISTING,
                    "cleanup": False,
                }
            )
            for row in rows
        ],
        warnings=["This permanently removes the selected key pair and can interrupt SSH access."],
    )


def removed(plan: Plan) -> bool:
    return all(not os.path.lexists(Path(row.identity).parent) for row in plan.resources)


def remove(io: ThreadIO, request: RemoveLocal, plan: Plan) -> Result:
    if plan != removal_plan(io, request) or plan.outcome != Outcome.READY:
        return Result(outcome=Outcome.BLOCKED, message="The local key pair changed. Preview again.")
    path = directory() / request.name
    reviewed = {Path(row.identity).name: row for row in plan.resources}
    records = record_tree(path)
    if records.keys() != reviewed.keys() or any(
        item[3] != (reviewed[name].before or "").rsplit(" ", 1)[-1]
        or stat.S_IMODE(item[2]) != reviewed[name].permissions
        for name, item in records.items()
    ):
        raise ValueError("The reviewed key files changed")
    remove_recorded(path, records)
    path.rmdir()
    return Result.observed(
        outcome=Outcome.CHANGED,
        message="Removed the reviewed local key files",
        resources=plan.resources,
    )
