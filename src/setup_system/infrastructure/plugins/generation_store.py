"""Read sealed worker generations and atomically publish their retained pointers."""

import configparser
import os
import re
from contextlib import ExitStack
from importlib.metadata import distributions
from pathlib import Path

from pydantic import Field
from setup_system_sdk import PLUGIN_GROUP
from setup_system_sdk.contracts.common import Identifier, Inputs
from setup_system_sdk.contracts.manifests import Manifest
from setup_system_sdk.contracts.operations import Executor
from setup_system_sdk.operations.files import retirement_checkpoint as checkpoint
from setup_system_sdk.operations.files.generations import bounded_file as _local_file
from setup_system_sdk.operations.files.generations import private_storage as _private

from setup_system.domain.releases import Activation, CatalogEntry
from setup_system.errors import normalize_failure
from setup_system.infrastructure.plugins.discovery import RELEASE_BYTES, Digest


class GenerationPointer(Inputs):
    generation: str = Field(pattern=r"^[0-9a-f]{32}$")
    digest: Digest
    plugin_id: Identifier


def plugin_root(env_root: Path, plugin_id: str) -> Path:
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", plugin_id):
        raise ValueError("Invalid plugin identity")
    return env_root / plugin_id


def read_generation(root: Path, pointer: GenerationPointer, *, staging: bool = False) -> Activation:
    from setup_system.infrastructure.plugins.lifecycle import verify_generation

    generation = root / pointer.generation
    _private(generation)
    if not staging:
        verify_generation(generation)
    metadata = Manifest.model_validate_json(
        _local_file(generation / "manifest.json", RELEASE_BYTES)
    )
    if metadata.id != pointer.plugin_id:
        raise ValueError("Stored plugin identity changed")
    locations = list((generation / "venv" / "lib").glob("python*/site-packages"))
    if len(locations) != 1:
        raise ValueError("Plugin worker environment is unavailable")
    entries = [
        ep
        for dist in distributions(path=[str(locations[0])])
        for ep in dist.entry_points
        if ep.group == PLUGIN_GROUP
    ]
    if (
        len(entries) != 1
        or entries[0].name != metadata.id
        or entries[0].value != metadata.entry_point
    ):
        raise ValueError("Installed plugin metadata changed")
    resources = locations[0] / metadata.entry_point.partition(":")[0].partition(".")[0]
    installed = Manifest.model_validate_json(
        _local_file(resources / "manifest.json", RELEASE_BYTES)
    )
    python = generation / "venv" / "bin" / "python"
    if installed != metadata or not python.is_file():
        raise ValueError("Plugin environment no longer matches the active receipt")
    return Activation(
        python,
        metadata,
        resources,
        Executor(
            plugin_id=metadata.id,
            version=metadata.version,
            release_digest=pointer.digest,
            generation=pointer.generation,
        ),
    )


def _state(env_root: Path, plugin_id: str, *, disabled: bool) -> Activation | None:
    root = plugin_root(env_root, plugin_id)
    if not root.exists():
        return None
    _private(env_root)
    _private(root)
    try:
        name = "disabled.json" if disabled else "active.json"
        pointer = GenerationPointer.model_validate_json(_local_file(root / name, 4096))
    except FileNotFoundError:
        return None
    if pointer.plugin_id != plugin_id:
        raise ValueError("Invalid active plugin receipt")
    return read_generation(root, pointer)


def active(env_root: Path, plugin_id: str) -> Activation | None:
    """Inspect a specific venv's distribution metadata without loading its modules."""
    root = plugin_root(env_root, plugin_id)
    if checkpoint.pending(root) or any(
        os.path.lexists(root / name) for name in ("disabled.json", ".retiring.json")
    ):
        return None
    return _state(env_root, plugin_id, disabled=False)


def retained(env_root: Path, identity: Executor) -> Activation:
    """Resolve an executor against a stored release receipt, including retired pointers."""
    root = plugin_root(env_root, identity.plugin_id)
    _private(env_root)
    _private(root)
    if checkpoint.pending(root) or os.path.lexists(root / ".retiring.json"):
        raise ValueError("Plugin retirement is in progress")
    for name in ("active.json", "disabled.json", identity.generation + ".json"):
        try:
            pointer = GenerationPointer.model_validate_json(_local_file(root / name, 4096))
        except FileNotFoundError:
            continue
        if (pointer.plugin_id, pointer.generation, pointer.digest) == (
            identity.plugin_id,
            identity.generation,
            identity.release_digest,
        ):
            state = read_generation(root, pointer)
            if state.executor == identity:
                return state
    raise ValueError("No matching retained release receipt")


def installed(env_root: Path) -> tuple[CatalogEntry, ...]:
    """Report active environments independently, retaining errors for broken workers."""
    if not env_root.exists():
        return ()
    _private(env_root)
    result = []
    from setup_system.infrastructure.plugins.pending_generation import (
        ALLOCATIONS,
        interrupted_creation,
    )

    paths = {p for p in env_root.iterdir() if p.name not in {checkpoint.NAMESPACE, ALLOCATIONS}}
    try:
        paths.update(env_root / name for name in checkpoint.targets(env_root))
    except (OSError, ValueError) as exc:
        detail = normalize_failure(exc, stage="inspect_generation")
        result.append(
            CatalogEntry(
                None, detail.message, source=env_root / checkpoint.NAMESPACE, failure=detail
            )
        )
    for path in sorted(paths):
        try:
            if checkpoint.pending(path) or os.path.lexists(path / ".retiring.json"):
                from setup_system.infrastructure.plugins.lifecycle import retirement_manifest

                result.append(CatalogEntry(retirement_manifest(path), source=path, disabled=True))
                continue
            disabled = os.path.lexists(path / "disabled.json")
            if disabled and os.path.lexists(path / "active.json"):
                raise ValueError("Extension has conflicting active and disabled receipts")
            pending = interrupted_creation(path)
            if pending:
                message = ValueError(
                    f"Interrupted activation of {pending.pointer.plugin_id}. "
                    f"Retry descriptor SHA-256 {pending.pointer.digest} to reconcile generation "
                    f"{pending.pointer.generation}."
                )
                detail = normalize_failure(message, stage="recover_activation")
                result.append(CatalogEntry(None, detail.message, source=path, failure=detail))
            state = _state(env_root, path.name, disabled=disabled)
            if state:
                result.append(
                    CatalogEntry(
                        state.manifest,
                        source=state.resources,
                        disabled=disabled,
                        active_digest=state.digest,
                    )
                )
        except (OSError, ValueError, TypeError, configparser.Error) as exc:
            detail = normalize_failure(exc, stage="inspect_generation")
            result.append(CatalogEntry(None, detail.message, source=path, failure=detail))
    return tuple(result)


def publish_pointer(root: Path, prior: bytes | None, pointer: GenerationPointer) -> None:
    """Replace the active pointer under the caller's exclusive plugin directory lock."""
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            current = _local_file(root / "active.json", 4096)
        except FileNotFoundError:
            current = None
        if (
            current != prior
            or checkpoint.pending(root)
            or any(os.path.lexists(root / name) for name in ("disabled.json", ".retiring.json"))
        ):
            raise ValueError("Plugin activation changed during staging")
        with ExitStack() as leases:
            if prior is not None:
                from setup_system.infrastructure.plugins.lifecycle import generation_lock

                previous = GenerationPointer.model_validate_json(prior)
                leases.enter_context(generation_lock(root / previous.generation, exclusive=True))
                receipt = root / (previous.generation + ".json")
                try:
                    os.link(root / "active.json", receipt, follow_symlinks=False)
                except FileExistsError:
                    if _local_file(receipt, 4096) != prior:
                        raise ValueError("Conflicting historical release receipt") from None
                os.fsync(fd)
            from setup_system.infrastructure.plugins.pending_generation import replace_active

            replace_active(root, pointer)
    finally:
        os.close(fd)
