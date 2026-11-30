"""Translate a submitted Docker CLI command to its uncertain or changed outcome."""

from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Plan, Result


def submitted(status: int, plan: Plan) -> Result:
    return Result(
        outcome=Outcome.UNKNOWN_OUTCOME if status else Outcome.CHANGED,
        message="Check Docker state" if status else "Docker action submitted",
        resources=plan.resources,
    )
