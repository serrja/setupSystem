"""Translate a submitted Docker CLI command to its uncertain or changed outcome."""

from __future__ import annotations

from setup_system.sdk.plugins import Outcome, Plan, Result


def submitted(status: int, plan: Plan) -> Result:
    return Result(
        outcome=Outcome.UNKNOWN_OUTCOME if status else Outcome.CHANGED,
        message="Check Docker state" if status else "Docker action submitted",
        resources=plan.resources,
    )
