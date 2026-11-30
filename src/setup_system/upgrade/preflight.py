"""Identify executions that still require the original host and worker protocol."""

import json
from functools import cache
from pathlib import Path
from uuid import UUID

from setup_system_sdk.contracts.operations import Executor
from setup_system_sdk.operations.files.generations import (
    bounded_file,
    generation_lock,
    private_storage,
    verify_generation,
)
from sqlalchemy.engine import Connection

from setup_system.infrastructure.plugins.storage_epoch import historical_workers


def _rollback_support(root: Path, executor: Executor, action: str) -> bool:
    """Read the action contract from its original sealed environment without loading its code."""
    private_storage(root)
    directory = root / executor.plugin_id
    private_storage(directory)
    generation = directory / executor.generation
    private_storage(generation)
    expected = {
        "plugin_id": executor.plugin_id,
        "digest": executor.release_digest,
        "generation": executor.generation,
    }
    with generation_lock(generation, exclusive=False):
        for name in ("active.json", "disabled.json", executor.generation + ".json"):
            try:
                pointer = json.loads(bounded_file(directory / name, 4096))
            except FileNotFoundError:
                continue
            if pointer == expected:
                break
        else:
            raise ValueError("No retained pointer matches the original executor")
        verify_generation(generation)
        manifest = json.loads(bounded_file(generation / "manifest.json", 1024 * 1024))
        if manifest["id"] != executor.plugin_id or manifest["version"] != executor.version:
            raise ValueError("Original executor differs from its sealed manifest")
        rows = [row for row in manifest["actions"] if row["id"] == action]
        if len(rows) != 1 or type(rows[0].get("supports_rollback")) is not bool:
            raise ValueError("Original action rollback contract is unavailable")
        return bool(rows[0]["supports_rollback"])


def require_settled_workers(connection: Connection) -> None:
    blockers = []
    root = historical_workers()
    rollback_support = cache(_rollback_support)
    for (
        operation,
        plugin,
        action,
        release,
        phase,
        rollback,
        snapshot,
        recovery,
        reserved,
    ) in connection.exec_driver_sql(
        """
        SELECT o.id, o.plugin, o.action, o.release, o.phase, r.phase, c.snapshot, c.recovery,
               EXISTS(SELECT 1 FROM reservations WHERE operation=o.id)
        FROM operations o
        LEFT JOIN rollbacks r ON r.operation=o.id
        LEFT JOIN confirmations c ON c.operation=o.id
        ORDER BY o.id
        """
    ):
        reason = ""
        if phase != "verified" or reserved or rollback in {"prepared", "unresolved"}:
            reason = "unfinished execution or reserved resources"
        elif rollback != "verified":
            if recovery:
                reason = "retained recovery journal"
            for (raw,) in connection.exec_driver_sql(
                "SELECT receipt FROM operation_steps WHERE operation=? AND receipt IS NOT NULL",
                (operation,),
            ):
                try:
                    envelope = json.loads(raw)
                    applied = envelope.get("applied", envelope)
                    if applied and applied.get("result", {}).get("recovery_id"):
                        confirmed = json.loads(snapshot)
                        executor = Executor.model_validate(confirmed["executor"])
                        if (
                            UUID(confirmed["operation_id"]) != UUID(operation)
                            or confirmed["action_id"] != action
                            or executor.plugin_id != plugin
                            or executor.release_digest != release
                        ):
                            raise ValueError("Retained confirmation identity differs")
                        if rollback_support(root, executor, action):
                            reason = "retained publication receipt"

                except (TypeError, AttributeError, ValueError, OSError, KeyError) as exc:
                    reason = f"cannot verify the retained publication receipt: {exc}"
        if reason:
            blockers.append(f"{operation} {plugin}/{action} {release}: {reason}")
    if blockers:
        raise ValueError(
            "This ledger still requires its recorded executors. Keep the original host, worker "
            "generations and backups. Run setup-system repair-retained with the matching runtime "
            "before migrating. The current protocol cannot advance these receipts:\n"
            + "\n".join(blockers)
        )
