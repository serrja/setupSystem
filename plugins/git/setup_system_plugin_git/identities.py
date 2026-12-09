"""Prepare native Git configuration fragments and publish the confirmed bytes."""

from __future__ import annotations

import hashlib
import subprocess
import tempfile
from pathlib import Path

from setup_system_plugin_linux.files.file_publication import observe
from setup_system_plugin_linux.files.managed_files import apply_files
from setup_system_plugin_linux.files.user_storage import checked_directory, inside_home

from setup_system.sdk.paths import user_paths
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_git.configuration.settings import Settings
from setup_system_plugin_git.configuration.style import style_fragment
from setup_system_plugin_git.models.edit import Edit as Edit
from setup_system_plugin_git.models.identity import Identity as Identity
from setup_system_plugin_git.models.import_identity import ImportIdentity as ImportIdentity
from setup_system_plugin_git.models.named_identity import NamedIdentity as NamedIdentity
from setup_system_plugin_git.models.repository_identity import (
    RepositoryIdentity as RepositoryIdentity,
)
from setup_system_plugin_git.models.style import Style as Style
from setup_system_plugin_git.models.use_identity import UseIdentity as UseIdentity


def git_config(
    io: ThreadIO, settings: Settings, path: Path, *args: str, missing: bool = False
) -> str:
    result = io.command(
        [str(settings.executable), "config", "--file", str(path), "--no-includes", *args],
        timeout=settings.timeout_seconds,
        check=False,
        max_output_bytes=settings.command_max_bytes,
        stdin=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "HOME": str(user_paths().home)},
    )
    if result.returncode and not (missing and result.returncode == 1):
        result.check_returncode()
    return result.stdout.removesuffix("\n")


def style_changes(
    io: ThreadIO,
    settings: Settings,
) -> list[Edit]:
    config = inside_home(user_paths().home / ".gitconfig")
    root = user_paths().config_dir
    fragment = inside_home(root / "git/setup-system-style.inc")
    content = style_fragment(settings.style_sections)
    before = observe(fragment)
    if before and before.sha256 != hashlib.sha256(content).hexdigest():
        raise ValueError("Review the existing Git style fragment")
    state = observe(config)
    original = config.read_bytes() if state else b""
    if len(original) > settings.config_max_bytes or (
        state and hashlib.sha256(original).hexdigest() != state.sha256
    ):
        raise ValueError("Global Git configuration changed or exceeds the size limit")
    with tempfile.TemporaryDirectory(prefix="git-style-") as stage:
        file = Path(stage) / "global"
        file.write_bytes(original)
        if (
            str(fragment)
            not in git_config(
                io, settings, file, "--get-all", "include.path", missing=True
            ).splitlines()
        ):
            git_config(io, settings, file, "--add", "include.path", str(fragment))
        return [
            Edit(path=fragment, state=before, content=content),
            Edit(path=config, state=state, content=file.read_bytes()),
        ]


def configure(
    io: ThreadIO, settings: Settings, identity: Identity, *, attach: bool = True
) -> list[Edit]:
    directory = checked_directory(inside_home(identity.directory))
    if not directory.is_dir() or any(ch in str(directory) for ch in "*?[]\\\n\r"):
        raise ValueError("Choose an existing literal directory inside HOME")
    root = user_paths().config_dir
    fragment = inside_home(root / "git" / "identities" / f"{identity.identity}.gitconfig")
    global_file = inside_home(user_paths().home / ".gitconfig")
    include = f"includeIf.gitdir:{directory}/.path"
    fields = {
        "user.name": identity.name,
        "user.email": identity.email,
        "user.useConfigOnly": "true",
        "core.editor": identity.editor,
        "commit.gpgSign": "true" if identity.signing_key else "false",
    }
    if identity.signing_key:
        fields["user.signingKey"] = identity.signing_key
        fields["gpg.format"] = "openpgp"
    changes_by_path = [(fragment, fields)]
    if attach:
        changes_by_path.append((global_file, {include: str(fragment)}))
    edits = []
    with tempfile.TemporaryDirectory(prefix="setup-system-git-identity-") as temp:
        for index, (path, changes) in enumerate(changes_by_path):
            checked_directory(path.parent)
            if path.exists() and path.stat().st_size > settings.config_max_bytes:
                raise ValueError("Git configuration exceeds the inspection limit")
            state = observe(path)
            staged = Path(temp) / str(index)
            original = path.read_bytes() if state else b""
            if state and hashlib.sha256(original).hexdigest() != state.sha256:
                raise ValueError("Git configuration changed during inspection")
            staged.write_bytes(original)
            if path == global_file:
                existing = git_config(
                    io, settings, staged, "--get-all", "--", include, missing=True
                )
                if existing and existing != str(fragment):
                    raise ValueError("A different include already manages this directory")
            elif original:
                allowed = {key.lower() for key in fields} | {"user.signingkey", "gpg.format"}
                keys = git_config(io, settings, staged, "--name-only", "--list").splitlines()
                if any(key.lower() not in allowed for key in keys):
                    raise ValueError("This identity contains additional user settings")
                if not identity.signing_key:
                    for key in ("user.signingKey", "gpg.format"):
                        if git_config(io, settings, staged, "--get-all", key, missing=True):
                            git_config(io, settings, staged, "--unset-all", key)
            for key, value in changes.items():
                if git_config(io, settings, staged, "--get-all", "--", key, missing=True) != value:
                    git_config(io, settings, staged, "--replace-all", "--", key, value)
                if git_config(io, settings, staged, "--get-all", "--", key) != value:
                    raise ValueError("Staged Git configuration failed readback")
            edits.append(Edit(path=path, state=state, content=staged.read_bytes()))
    return edits


def repository(io: ThreadIO, settings: Settings, path: Path) -> Path:
    path = checked_directory(inside_home(path))
    if not (path / ".git").is_dir() or (path / ".git").is_symlink():
        raise ValueError("Select an ordinary checkout with its own Git directory")
    rc, top = repo_git(io, settings, path, "rev-parse", "--show-toplevel")
    if rc or top != str(path):
        raise ValueError("Select the exact checkout root")
    return path


def repo_git(io: ThreadIO, settings: Settings, repo: Path, *args: str) -> tuple[int, str]:
    response = io.command(
        [str(settings.executable), "-C", str(repo), *args],
        timeout=settings.timeout_seconds,
        check=False,
        stdin=subprocess.DEVNULL,
        max_output_bytes=settings.command_max_bytes,
    )
    return response.returncode, response.stdout.removesuffix("\n")


def author_fields(io: ThreadIO, settings: Settings, inputs: UseIdentity) -> dict[str, str]:
    root = user_paths().config_dir
    path = inside_home(root / "git" / "identities" / f"{inputs.identity}.gitconfig")
    if observe(path) is None:
        raise ValueError("Select an existing identity fragment")
    names = git_config(io, settings, path, "--name-only", "--list").splitlines()
    allowed = {
        "user.name",
        "user.email",
        "user.useconfigonly",
        "user.signingkey",
        "commit.gpgsign",
        "gpg.format",
        "core.editor",
    }
    if not set(names) <= allowed:
        raise ValueError("The identity fragment contains unrelated settings")
    fields = {key: git_config(io, settings, path, "--get-all", key) for key in names}
    if (
        not fields.get("user.name")
        or not fields.get("user.email")
        or any("\n" in v for v in fields.values())
    ):
        raise ValueError("Invalid or repeated identity fields")
    if fields.get("core.editor", "nvim") not in {"nvim", "vim", "nano"}:
        raise ValueError("The identity selects an unsupported editor")
    return fields


def import_identity(io: ThreadIO, settings: Settings, selection: ImportIdentity) -> list[Edit]:
    repo = repository(io, settings, selection.repository)
    fields = {}
    for key in ("user.name", "user.email", "user.signingKey"):
        rc, value = repo_git(io, settings, repo, "config", "--includes", "--get", key)
        if rc and (rc != 1 or key != "user.signingKey"):
            raise ValueError("Source repository has no complete author identity")
        fields[key] = value
    identity = Identity(
        identity=selection.identity,
        directory=repo,
        name=fields["user.name"],
        email=fields["user.email"],
        signing_key=fields["user.signingKey"],
    )
    edits = configure(io, settings, identity, attach=False)
    if any(e.state and e.state.sha256 != e.resource().after for e in edits):
        raise ValueError("Choose a new identity name or explicitly edit the existing one")
    return edits


def checkout_edits(io: ThreadIO, settings: Settings, selection: UseIdentity) -> list[Edit]:
    repo = repository(io, settings, selection.repository)
    cfg = repo / ".git/config"
    state = observe(cfg)
    if not state or cfg.stat().st_size > settings.config_max_bytes:
        raise ValueError("Repository configuration unavailable or oversized")
    if (
        repo_git(io, settings, repo, "config", "--bool", "--get", "extensions.worktreeConfig")[1]
        == "true"
    ):
        raise ValueError("Per-worktree identities need a separate reviewed operation")
    with tempfile.TemporaryDirectory(prefix="setup-git-repository-") as temp:
        staged = Path(temp) / "config"
        original = cfg.read_bytes()
        if hashlib.sha256(original).hexdigest() != state.sha256:
            raise ValueError("Repository configuration changed")
        staged.write_bytes(original)
        for key, value in author_fields(io, settings, selection).items():
            if git_config(io, settings, staged, "--get-all", "--", key, missing=True) != value:
                git_config(io, settings, staged, "--replace-all", "--", key, value)
        return [Edit(path=cfg, state=state, content=staged.read_bytes())]


def verified_identity(io: ThreadIO, settings: Settings, selection: UseIdentity) -> bool:
    repo = repository(io, settings, selection.repository)
    return all(
        repo_git(io, settings, repo, "config", "--includes", "--get", key) == (0, value)
        for key, value in author_fields(io, settings, selection).items()
    )


def publish(edits: list[Edit]) -> None:
    apply_files(
        {edit.path: edit.content for edit in edits},
        expected={edit.path: edit.state for edit in edits},
        modes={edit.path: 0o600 for edit in edits if edit.state is None},
    )
