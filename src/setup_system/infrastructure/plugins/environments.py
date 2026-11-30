"""Activate reviewed descriptors and publish a worker only after validation."""

import asyncio
import os
import tempfile
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

import anyio
from packaging.version import Version
from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import OperationError
from setup_system_sdk.operations.files import retirement_checkpoint as checkpoint
from setup_system_sdk.operations.files.generations import bounded_file as _local_file
from setup_system_sdk.operations.files.generations import generation_lock, seal_generation
from setup_system_sdk.operations.files.generations import private_storage as _private
from setup_system_sdk.ports.download import DownloadPort

from setup_system.domain.releases import Activation, ReleaseRecord
from setup_system.errors import normalize_failure
from setup_system.infrastructure.plugins import uv_runtime
from setup_system.infrastructure.plugins.activation_errors import ActivationStage, activation_error
from setup_system.infrastructure.plugins.artifacts import fetch_artifacts
from setup_system.infrastructure.plugins.builder import EnvironmentBuilder
from setup_system.infrastructure.plugins.discovery import Release, TrustPolicy
from setup_system.infrastructure.plugins.generation_store import (
    GenerationPointer,
    plugin_root,
    publish_pointer,
    read_generation,
)
from setup_system.infrastructure.plugins.pending_generation import (
    active_bytes,
    begin_creation,
    reconcile_creation,
)
from setup_system.infrastructure.plugins.runtime_target import RuntimeTarget
from setup_system.infrastructure.plugins.wheels import verify_layout


async def install_release(
    release: Release,
    *,
    policy: TrustPolicy,
    env_root: Path,
    validate_settings: Callable[[Activation], Awaitable[None]],
    client: DownloadPort | None = None,
    progress: Callable[[str], Awaitable[None]] | None = None,
) -> Activation:
    """Activate a complete pinned closure after metadata, dependency and backend readback."""

    async def report(message: str) -> None:
        if progress:
            await progress(message)

    if await run_sync(lambda: release.digest) not in policy.digests:
        raise activation_error(
            ErrorCode.AUTHORIZATION,
            ActivationStage.DESCRIPTOR,
            "Explicit trust in an independently verified release digest is required.",
        )
    target = RuntimeTarget.selected()
    selected = await run_sync(release.selected, target)
    root = plugin_root(env_root, selected.manifest.id)
    await run_sync(_private, env_root, create=True)

    def create_plugin_root() -> None:
        with checkpoint.allow_creation(root):
            _private(root, create=True)

    await run_sync(create_plugin_root)
    with generation_lock(root, exclusive=True):
        return await _install_locked(
            root, release, selected, target, policy, client, report, validate_settings
        )


async def _install_locked(
    root: Path,
    release: Release,
    selected: ReleaseRecord,
    target: RuntimeTarget,
    policy: TrustPolicy,
    client: DownloadPort | None,
    report: Callable[[str], Awaitable[None]],
    validate_settings: Callable[[Activation], Awaitable[None]],
) -> Activation:
    if await run_sync(os.path.lexists, root / ".retiring.json"):
        raise ValueError("Finish the interrupted extension removal before updating")
    if await run_sync(os.path.lexists, root / "disabled.json"):
        raise ValueError("Enable the disabled extension before updating it")
    await run_sync(reconcile_creation, root, release.digest)
    prior = await run_sync(active_bytes, root)
    if prior:
        previous = await run_sync(
            read_generation, root, GenerationPointer.model_validate_json(prior)
        )
        if previous.digest == release.digest:
            await report("The selected plugin release is already active.")
            return previous
        if Version(selected.manifest.version) < Version(previous.manifest.version):
            raise ValueError("A plugin update cannot downgrade the active release")
    generation = root / uuid.uuid4().hex
    pointer = GenerationPointer(
        generation=generation.name, digest=release.digest, plugin_id=selected.manifest.id
    )
    await run_sync(begin_creation, root, pointer, prior)
    committed = False
    step = ActivationStage.CREATE
    try:
        with tempfile.TemporaryDirectory(dir=generation) as staging:
            stage = Path(staging)
            step = ActivationStage.DOWNLOAD
            await fetch_artifacts(release, selected, policy, stage, client, report)
            step = ActivationStage.ARCHIVE
            await report("Verifying wheel contents and dependency closure.")
            await run_sync(verify_layout, stage, selected, target)
            step = ActivationStage.INSTALLER
            await report("Preparing the verified plugin installer.")
            installer = await uv_runtime.executable(stage)
            builder = EnvironmentBuilder(installer, generation / "venv", stage, target)
            step = ActivationStage.CREATE
            await report("Creating the isolated plugin environment.")
            await builder.create()
            step = ActivationStage.INSTALL
            await report("Installing the reviewed plugin wheels.")
            await builder.install(selected)
            step = ActivationStage.DEPENDENCIES
            await report("Checking installed plugin dependencies.")
            await builder.check()
            step = ActivationStage.BACKEND
            (generation / "manifest.json").write_text(selected.manifest.model_dump_json())
            state = await run_sync(read_generation, root, pointer, staging=True)
            step = ActivationStage.SETTINGS
            await report("Loading the worker backend and validating plugin settings.")
            await validate_settings(state)
        step = ActivationStage.SEAL
        await report("Sealing the verified plugin environment.")
        sealing = asyncio.create_task(run_sync(seal_generation, generation))
        try:
            await asyncio.shield(sealing)
        except asyncio.CancelledError:
            await sealing
            raise
        step = ActivationStage.PUBLISH
        await report("Publishing the active generation pointer.")
        # Once replacement can begin, preserve the sealed generation until readback.
        committed = True
        publication = asyncio.create_task(run_sync(publish_pointer, root, prior, pointer))
        try:
            try:
                await asyncio.shield(publication)
            except asyncio.CancelledError:
                await publication
        except Exception as exc:
            try:
                observed = await run_sync(_local_file, root / "active.json", 4096)
            except FileNotFoundError:
                observed = None
            except (OSError, ValueError) as read_error:
                raise activation_error(
                    ErrorCode.UNKNOWN_OUTCOME,
                    step,
                    f"Could not read the active pointer after publishing {pointer.generation}.",
                ) from ExceptionGroup("Publication and readback failed", [exc, read_error])
            if observed == prior:
                committed = False
                raise
            raise activation_error(
                ErrorCode.UNKNOWN_OUTCOME,
                step,
                f"The active pointer changed while publishing {pointer.generation}. "
                "Inspect the retained generation before retrying.",
            ) from exc
        finalizing = asyncio.create_task(
            run_sync(reconcile_creation, root, release.digest, published=True)
        )
        try:
            await asyncio.shield(finalizing)
        except asyncio.CancelledError:
            await finalizing
        return state
    except Exception as exc:
        detail = normalize_failure(exc, stage=step).model_copy(
            update={"plugin_id": selected.manifest.id, "generation": pointer.generation}
        )
        raise OperationError(detail) from exc
    finally:
        if not committed:
            with anyio.CancelScope(shield=True):
                await run_sync(reconcile_creation, root, release.digest)
