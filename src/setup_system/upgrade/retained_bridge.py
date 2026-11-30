"""Executed only by the operator-selected, digest-checked third-generation host."""

from __future__ import annotations

import getpass
import sys
from importlib import import_module
from pathlib import Path
from typing import Any
from uuid import UUID


async def run() -> None:
    import setup_system_sdk
    from pydantic import SecretBytes

    outcome = import_module("setup_system_sdk.enums.operation").Outcome
    from setup_system_sdk.version import SDK_VERSION

    import setup_system

    runtime = import_module("setup_system.bootstrap").runtime
    migrate = import_module("setup_system.entrypoint")._migrate

    if SDK_VERSION != "3.0" or any(
        mod.__file__ is None or not Path(mod.__file__).resolve().is_relative_to(sys.prefix)
        for mod in (setup_system, setup_system_sdk)
    ):
        raise ValueError("Install the compatible SDK 3 host into the selected retained environment")
    action = sys.argv[1]
    if action == "migrate":
        await migrate()
        return
    operation = UUID(sys.argv[2])
    async with runtime() as services:
        recovery = services.recovery
        if action == "inspect":
            result = await recovery.inspect(operation)
            print(result.message)
            if result.outcome not in (outcome.COMPLETE, outcome.NEEDS_USER_ACTION):
                raise SystemExit(1)
            return
        if action == "rollback":
            snapshot = await recovery.rollback(operation)
            if snapshot.rollback_of != operation:
                raise ValueError("Historical rollback refers to a different operation")
            plan = snapshot.plan
        elif action == "resume":
            resume = await recovery.plan(operation)
            if resume.snapshot.operation_id != operation:
                raise ValueError("Historical resume refers to a different operation")
            plan = resume.snapshot.plan
        elif action == "reconcile":
            reconciliation = await recovery.preview_reconciliation(operation)
            if reconciliation.operation_id != operation:
                raise ValueError("Historical reconciliation refers to a different operation")
            plan = reconciliation.result
            if plan.outcome != outcome.COMPLETE:
                raise ValueError(plan.message)
        else:
            raise ValueError("Unsupported historical recovery method")

        print(f"Historical {action} for operation {operation}")
        print(plan.message if action == "reconcile" else plan.summary)
        if action != "reconcile":
            for warning in plan.warnings:
                print(warning)
        for row in plan.resources:
            print(row.description())
        if not sys.stdin.isatty() or input("Type the operation UUID to confirm: ") != str(
            operation
        ):
            raise SystemExit("Recovery was not confirmed")

        async def authorize(request: Any) -> SecretBytes | None:
            approved = {
                (
                    step.step_key,
                    step.executor.plugin_id,
                    step.executor.version,
                    step.executor.release_digest,
                )
                for step in resume.snapshot.plan.steps
            }
            executor = request.executor
            if (
                request.operation_id != operation
                or (request.step_key, executor.plugin_id, executor.version, executor.release_digest)
                not in approved
            ):
                raise ValueError("Authorization exceeds the retained operation")
            secret = getpass.getpass(f"Authorize {request.executor.plugin_id} for {operation}: ")
            return SecretBytes(secret.encode()) if secret else None

        if action == "rollback":
            result = await services.operations.apply(snapshot)
        elif action == "resume":
            result = await recovery.apply(resume, authorize)
        else:
            result = await recovery.reconcile(reconciliation)
        print(result.message)
        if result.outcome not in {
            outcome.COMPLETE,
            outcome.CHANGED,
            outcome.NO_CHANGES,
            outcome.NEEDS_REBOOT,
        }:
            raise SystemExit(1)


if __name__ == "__main__":
    import anyio

    anyio.run(run)
