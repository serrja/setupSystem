"""Stage an immutable user tool release and publish only its reviewed executable wrappers."""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import tempfile
import uuid
from enum import StrEnum
from pathlib import Path
from typing import ClassVar

from platformdirs import user_data_path
from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.failure_reporting import failure_report
from setup_system_sdk.adapters.process_logs import diagnostic_directory, run_logged
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.enums.resources import (
    FileResourceKind,
    ResourceEffect,
    ResourceOwnership,
)
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.operations.files import retirement_checkpoint as checkpoint
from setup_system_sdk.operations.files.file_publication import move_new, observe
from setup_system_sdk.operations.files.generations import (
    fingerprint,
    generation_lock,
    seal_generation,
)
from setup_system_sdk.operations.files.managed_files import apply_files
from setup_system_sdk.operations.files.recorded_tree import record_tree, remove_recorded
from setup_system_sdk.operations.files.user_storage import (
    checked_directory,
    inside_home,
    private_directory,
    safe_file,
)
from setup_system_sdk.ports.process import ProcessSpec
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.services import ActionServices

from setup_system_toolchain import creation
from setup_system_toolchain.creation import CreationPhase


class ToolAction(StrEnum):
    REMOVE = "remove-tools"


class ToolResource(StrEnum):
    GENERATION = "toolchain_generation"


async def execute(argv: list[str], stage: Path, context: PluginContext) -> None:
    """Run uv with this request's process budget and host-owned sanitized logs."""
    processes = context.processes
    if processes is None:
        raise ValueError("Tool resolution requires a process grant")
    spec = ProcessSpec(
        tuple(argv),
        cwd=stage,
        timeout=processes.query_timeout,
        grace=processes.grace,
        env={
            "HOME": str(stage),
            "TMPDIR": str(stage),
            "PATH": "/usr/bin:/bin",
            "LANG": "C.UTF-8",
            "UV_NO_CONFIG": "1",
            "UV_NO_PROGRESS": "1",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
        },
    )
    await run_logged(processes.runner, spec, folder=diagnostic_directory(), stage="tool_install")


class Removal(Inputs):
    generation: str
    files: dict[str, tuple[int, int, int, str]]


def _checked_generation(path: Path, digest: str | None) -> Removal | None:
    if checkpoint.pending(path):
        saved = checkpoint.load(path, ".removing.json")
        checkpoint.check_target(path, saved)
        record = Removal.model_validate_json(saved.payload)
        if record.generation != digest or path.name != digest:
            raise ValueError("Tool generation retirement belongs to a different release")
        return record
    checked_directory(path)
    if path.name != digest:
        raise ValueError("Tool generation differs from its installed identity")
    marker = path / ".removing.json"
    if os.path.lexists(marker):
        safe_file(marker, os.getuid())
        with os.fdopen(
            os.open(marker, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb"
        ) as stream:
            data = stream.read(64 * 1024 * 1024 + 1)
        if len(data) > 64 * 1024 * 1024:
            raise ValueError("Tool retirement record exceeds the limit")
        record = Removal.model_validate_json(data)
        if record.generation != digest or any(
            record.files.get(key) != entry for key, entry in record_tree(path, marker).items()
        ):
            raise ValueError("A tool generation changed during cleanup")
        return record
    seal = path / "generation.sha256"
    if (
        seal.is_symlink()
        or not seal.is_file()
        or seal.stat().st_size != 64
        or fingerprint(path) != seal.read_text()
    ):
        raise ValueError("A tool generation changed after publication")
    return None


def _remove_generation(path: Path, digest: str | None) -> None:
    if checkpoint.pending(path):
        record = _checked_generation(path, digest)
        assert record
        checkpoint.finish(path, ".removing.json", record.model_dump_json().encode())
        return
    with generation_lock(path, exclusive=True):
        marker = path / ".removing.json"
        record = _checked_generation(path, digest)
        if record is None:
            record = Removal(generation=path.name, files=record_tree(path))
            _checked_generation(path, digest)
            checkpoint.publish(path, marker.name, record.model_dump_json().encode(), path.parent)
        remove_recorded(path, record.files, marker)
        checkpoint.finish(path, marker.name, record.model_dump_json().encode())


def _remove_wrapper(path: Path, row: Resource) -> None:
    holding = path.with_name(".setup-system-retire-" + uuid.uuid4().hex)
    move_new(path, holding)
    try:
        observed = observe(holding)
        if observed is None or observed.sha256 != row.before or observed.mode != row.permissions:
            raise ValueError("Command file changed during cleanup")
        holding.unlink()
    except (OSError, ValueError):
        if holding.exists():
            move_new(holding, path)
        raise


class Toolchain(ActionServices):
    """Keep generations under one plugin and expose fixed tools to the user's editor."""

    plugin_id: ClassVar[str]
    binaries: ClassVar[dict[str, str]]

    async def lock(self, stage: Path, settings: PluginSettings, context: PluginContext) -> bytes:
        raise NotImplementedError

    async def install_tools(
        self, stage: Path, folder: Path, lock: bytes, context: PluginContext
    ) -> None:
        raise NotImplementedError

    def storage(self) -> Path:
        return inside_home(user_data_path("setup-system") / "toolchains" / self.plugin_id)

    def tool_binaries(self, settings: PluginSettings) -> dict[str, str]:
        return self.binaries

    def links(self, generation: Path, settings: PluginSettings) -> dict[Path, bytes]:
        links = {}
        pointer = generation.parent / "active"
        for name, binary in self.tool_binaries(settings).items():
            body = (
                "#!/bin/sh\nexport PYTHONDONTWRITEBYTECODE=1\n"
                f"IFS= read -r generation < {shlex.quote(str(pointer))} || exit 1\n"
                'case "$generation" in *[!a-f0-9]*|"") exit 1;; esac\n'
                f'exec {shlex.quote(str(generation.parent))}/"$generation"/'
                f'{shlex.quote(binary)} "$@"\n'
            )
            links[inside_home(Path.home() / ".local/bin" / name)] = body.encode()
        # Switch the generation only after its executable wrappers are available.
        links[pointer] = (generation.name + "\n").encode()
        return links

    def status(self, settings: PluginSettings, holdings: tuple[Resource, ...]) -> Plan:
        names = self.tool_binaries(settings)
        root = self.storage()
        rows = [
            r
            for r in holdings
            if r.kind == ToolResource.GENERATION
            and Path(r.identity).parent == root
            and r.ownership is ResourceOwnership.CREATED
        ]
        for row in rows:
            folder = Path(row.identity)
            checked_directory(folder)
            if self.verify_generation(folder, settings) and all(
                (state := observe(link)) is not None
                and state.sha256 == hashlib.sha256(body).hexdigest()
                for link, body in self.links(folder, settings).items()
            ):
                return Plan(
                    summary="Configured tools are available",
                    outcome=Outcome.NO_CHANGES,
                    resources=[row],
                )
        return Plan(
            summary="Configure the selected tools: " + ", ".join(names),
            outcome=Outcome.NEEDS_USER_ACTION,
        )

    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        plan = await run_sync(self.status, settings, context.holdings if context else ())
        return Result(outcome=plan.outcome, message=plan.summary, resources=plan.resources)

    def verify_generation(self, folder: Path, settings: PluginSettings) -> bool:
        return all(
            (folder / binary).is_file()
            and os.access(folder / binary, os.X_OK)
            and (folder / binary).resolve().is_relative_to(folder)
            for binary in self.tool_binaries(settings).values()
        )

    def _plan(self, lock: bytes, settings: PluginSettings, holdings: tuple[Resource, ...]) -> Plan:
        digest = hashlib.sha256(lock).hexdigest()
        root = self.storage()
        checked_directory(root)
        folder = root / digest
        owned = {r.identity: r for r in holdings if r.ownership is ResourceOwnership.CREATED}
        if checkpoint.pending(folder):
            raise ValueError("Finish the interrupted tool generation retirement")
        record = creation.load(folder)
        if record and record.phase not in {CreationPhase.ABORTED, CreationPhase.ACTIVE}:
            raise ValueError(
                f"Pending {record.phase} tool generation {digest} for operation "
                f"{record.operation_id}. Run the toolchain repair command."
            )
        exists = folder.exists() or folder.is_symlink()
        if exists:
            checked_directory(folder)
            if str(folder) not in owned or not self.verify_generation(folder, settings):
                raise ValueError("Existing tool path needs explicit recovery before a change")
            seal = folder / "generation.sha256"
            if (
                not seal.is_file()
                or seal.is_symlink()
                or seal.stat().st_size != 64
                or fingerprint(folder) != seal.read_text()
            ):
                raise ValueError("Installed tool generation has local changes")
        changed = not exists
        resources = [
            Resource(
                kind=ToolResource.GENERATION,
                identity=str(folder),
                before=digest if exists else None,
                after=digest,
                ownership=ResourceOwnership.CREATED,
                cleanup=True,
                permissions=0o700,
            )
        ]
        for path, content in self.links(folder, settings).items():
            checked_directory(path.parent)
            old = observe(path)
            if old and (str(path) not in owned or owned[str(path)].after != old.sha256):
                raise ValueError(
                    "An existing or edited tool path is outside this plugin's ownership"
                )
            after = hashlib.sha256(content).hexdigest()
            changed |= not old or old.sha256 != after
            resources.append(
                Resource(
                    kind=FileResourceKind.FILE,
                    identity=str(path),
                    ownership=ResourceOwnership.CREATED,
                    before=old.sha256 if old else None,
                    before_permissions=old.mode if old else None,
                    after=after,
                    permissions=0o755 if path.parent.name == "bin" else 0o600,
                    cleanup=True,
                )
            )
        return Plan(
            summary="Publish the verified tool generation and selected command paths",
            warnings=["Existing tool generations are retained for recovery."],
            resources=resources,
            outcome=Outcome.READY if changed else Outcome.NO_CHANGES,
        )

    def remove_plan(self, holdings: tuple[Resource, ...]) -> Plan:
        root = self.storage()
        allowed = {inside_home(Path.home() / ".local/bin" / name) for name in self.binaries}
        allowed.update((root / "modules.txt", root / "active"))
        rows = []
        for item in holdings:
            if (
                item.ownership is not ResourceOwnership.CREATED
                or not item.cleanup
                or item.consumers
            ):
                continue
            path = (
                inside_home(Path(item.identity))
                if item.kind in {FileResourceKind.FILE, ToolResource.GENERATION}
                else None
            )
            if path is None:
                continue
            if item.kind == FileResourceKind.FILE:
                if path not in allowed:
                    continue
                state = observe(path)
                if state is None:
                    continue
                if state.sha256 != item.after or state.mode != item.permissions:
                    raise ValueError("A managed command changed after publication")
            else:
                if path.parent != root or not re.fullmatch(r"[a-f0-9]{64}", path.name):
                    raise ValueError("Tool generation path does not belong to this plugin")
                if not os.path.lexists(path) and not checkpoint.pending(path):
                    continue
                _checked_generation(path, item.after)
            rows.append(
                item.model_copy(
                    update={"effect": ResourceEffect.REMOVE, "before": item.after, "after": None}
                )
            )
        rows.sort(key=lambda r: (r.kind != FileResourceKind.FILE, r.identity))
        return Plan(
            summary="Remove the listed command files and unchanged private tool generations",
            warnings=["Close tools using these generations before removal."],
            resources=rows,
            outcome=Outcome.READY if rows else Outcome.NO_CHANGES,
        )

    def remove(self, plan: Plan, holdings: tuple[Resource, ...]) -> Result:
        if self.remove_plan(holdings) != plan:
            raise ValueError("Owned tool state changed before cleanup")
        done: list[Resource] = []
        try:
            for row in plan.resources:
                path = Path(row.identity)
                if row.kind == FileResourceKind.FILE:
                    _remove_wrapper(path, row)
                else:
                    _remove_generation(path, row.before)
                done.append(row.model_copy(update={"verified": True}))
        except (OSError, ValueError) as error:
            return Result(
                failure=failure_report(error, stage="tool_remove"),
                outcome=Outcome.PARTIAL,
                message="Inspect changed tool resources before resuming",
                resources=done,
            )
        return Result(outcome=Outcome.CHANGED, message="Owned tools removed", resources=done)

    async def plan_status(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        return await run_sync(self.status, settings, self.holdings)

    async def plan_removal(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        return await run_sync(self.remove_plan, self.holdings)

    async def plan_generation(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Plan:
        if context is None:
            raise ValueError("Tool generation planning requires a worker context")
        with tempfile.TemporaryDirectory() as stage:
            lock = await self.lock(Path(stage), settings, context)
            return await run_sync(self._plan, lock, settings, context.holdings)

    async def execute_removal(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
        context: PluginContext,
    ) -> Result:
        return await run_sync(self.remove, plan, context.holdings)

    async def build_generation(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
        context: PluginContext,
    ) -> Result:
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            lock = await self.lock(stage, settings, context)
            folder = self.storage() / hashlib.sha256(lock).hexdigest()
            with private_directory(folder.parent), checkpoint.allow_creation(folder):
                if await run_sync(self._plan, lock, settings, context.holdings) != plan:
                    raise ValueError("The reviewed tool release or command paths changed")
                record = None
                if not folder.exists():
                    record = creation.begin(folder, context.operation_id, context.executor)
                    try:
                        await self.install_tools(stage, folder, lock, context)
                        if not await run_sync(self.verify_generation, folder, settings):
                            raise ValueError("Tool executable readback failed")
                        await run_sync(seal_generation, folder)
                        record = creation.transition(folder, record, CreationPhase.SEALED)
                    except BaseException:
                        creation.preserve_unpublished(folder, record)
                        raise
                desired = self.links(folder, settings)
                links = {r.identity: r for r in plan.resources if r.kind == FileResourceKind.FILE}
                old = {p: observe(p) for p in desired}
                if set(links) != {str(p) for p in desired} or any(
                    (prior.sha256 if prior else None, prior.mode if prior else None)
                    != (links[str(p)].before, links[str(p)].before_permissions)
                    for p, prior in old.items()
                ):
                    if record:
                        creation.preserve_unpublished(folder, record)
                    raise ValueError("A command or active pointer changed before publication")
                if record:
                    record = creation.transition(folder, record, CreationPhase.PUBLISHING)
                await run_sync(
                    apply_files,
                    desired,
                    expected=old,
                    modes={
                        Path(r.identity): r.permissions
                        for r in links.values()
                        if r.permissions is not None
                    },
                )
                if record:
                    creation.transition(folder, record, CreationPhase.ACTIVE)
                return Result(
                    outcome=Outcome.CHANGED,
                    message="Tool generation published",
                    resources=plan.resources,
                )

    async def observe_removal(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        if any(
            row.effect is not ResourceEffect.REMOVE
            or row.kind not in {FileResourceKind.FILE, ToolResource.GENERATION}
            for row in plan.resources
        ):
            raise ValueError("Unexpected resource in tool generation removal")
        good = await run_sync(
            lambda: all(
                not os.path.lexists(r.identity)
                and not (r.kind == ToolResource.GENERATION and checkpoint.pending(Path(r.identity)))
                for r in plan.resources
            )
        )
        return Result.observed(
            outcome=Outcome.COMPLETE if good else Outcome.PARTIAL,
            message="Removal readback complete" if good else "A target still exists",
            resources=plan.resources,
        )

    async def observe_generation(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        if context is None:
            raise ValueError("Tool generation readback requires a worker context")
        generations = [r for r in plan.resources if r.kind == ToolResource.GENERATION]
        if len(generations) != 1:
            raise ValueError("Tool configuration requires one approved generation")
        generation = generations[0]
        folder = Path(generation.identity)
        links = [r for r in plan.resources if r.kind == FileResourceKind.FILE]

        def matches() -> bool:
            if (
                not self.verify_generation(folder, settings)
                or _checked_generation(folder, generation.after) is not None
            ):
                return False
            return all(
                (current := observe(Path(row.identity))) is not None
                and (current.sha256, current.mode) == (row.after, row.permissions)
                for row in links
            )

        def unpublished() -> bool:
            record = creation.load(folder)
            return bool(
                record
                and record.operation_id == context.operation_id
                and record.executor == context.executor
                and record.phase is CreationPhase.ABORTED
                and generation.before is None
                and not os.path.lexists(folder)
                and all(
                    (
                        (state.sha256, state.mode)
                        if (state := observe(Path(row.identity)))
                        else (None, None)
                    )
                    == (row.before, row.before_permissions)
                    for row in links
                )
            )

        if await run_sync(unpublished):
            return Result(
                outcome=Outcome.NOT_APPLIED,
                message="No public tool paths changed. Review and retry the retained operation.",
                resources=plan.resources,
            )
        good = await run_sync(matches)
        return Result.observed(
            outcome=Outcome.COMPLETE if good else Outcome.PARTIAL,
            resources=plan.resources,
            message="Toolchain readback complete"
            if good
            else "The installed tools differ from the confirmed plan",
        )
