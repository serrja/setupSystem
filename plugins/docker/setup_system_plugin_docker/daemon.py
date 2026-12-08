"""Publish rootless daemon configuration and verify the selected Engine."""

from __future__ import annotations

from setup_system_plugin_linux.files.publication import FilePublication

from setup_system.sdk.plugins import ActionCall, Outcome, Plan, Result, bounded
from setup_system_plugin_docker import mode
from setup_system_plugin_docker import program_configuration as configuration
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.enums import EngineMode


def daemon_files(call: ActionCall[Settings, configuration.Daemon]) -> FilePublication:
    return FilePublication(
        lambda action, settings, inputs: dict([configuration.daemon_file(call.inputs)]),
        lambda path: 0o600,
        False,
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
