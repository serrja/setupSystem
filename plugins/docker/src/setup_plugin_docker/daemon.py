"""Publish rootless daemon configuration and verify the selected Engine."""

from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.operations.files.publication import FilePublication
from setup_system_sdk.runtime.bindings import ActionCall, bounded

from setup_plugin_docker import configuration, mode
from setup_plugin_docker.enums import EngineMode
from setup_plugin_docker.models import Settings


def daemon_files(call: ActionCall[Settings, configuration.Daemon]) -> FilePublication:
    return FilePublication(
        lambda action, settings, inputs: dict([configuration.daemon_file(call.inputs)]),
        lambda path: 0o600,
        False,
        call.holdings,
    )


@bounded
def configuration_plan(call: ActionCall[Settings, configuration.Daemon]) -> Plan:
    if call.settings.mode is not EngineMode.ROOTLESS:
        return Plan(
            outcome=Outcome.BLOCKED,
            summary="Choose rootless mode for the user daemon settings",
        )
    plan = daemon_files(call).prepare(call.action_id, call.settings, call.inputs)
    return plan.model_copy(
        update={"warnings": ["Restart separately to apply logging options to new containers."]}
    )


@bounded
def configure(call: ActionCall[Settings, configuration.Daemon], plan: Plan) -> Result:
    return daemon_files(call).mutate(call.action_id, call.settings, call.inputs, plan)


async def verify_configuration(
    call: ActionCall[Settings, configuration.Daemon], plan: Plan
) -> Result:
    return await daemon_files(call).verify(plan, call.settings, call.inputs, call.context)


@bounded
def mode_plan(call: ActionCall[Settings, mode.DaemonMode]) -> Plan:
    return mode.prepare(call.io, call.context, call.settings, call.inputs)


@bounded
def select(call: ActionCall[Settings, mode.DaemonMode], plan: Plan) -> Result:
    return mode.mutate(call.io, call.context, call.settings, call.inputs, plan)


async def verify_selection(call: ActionCall[Settings, mode.DaemonMode], plan: Plan) -> Result:
    return await mode.verify(call.io, call.context, call.settings, call.inputs, plan)
