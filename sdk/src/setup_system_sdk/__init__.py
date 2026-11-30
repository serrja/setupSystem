"""Public SDK contracts shared by the host and plugin workers."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.manifests import Action, Manifest
from setup_system_sdk.contracts.operations import (
    ActionEvent,
    Executor,
    Plan,
    Receipt,
    Result,
    Snapshot,
    StepPlan,
)
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.version import PLUGIN_GROUP, SDK_VERSION

__all__ = (
    "PLUGIN_GROUP",
    "SDK_VERSION",
    "Action",
    "ActionEvent",
    "Executor",
    "Inputs",
    "Manifest",
    "Outcome",
    "Plan",
    "PluginSettings",
    "Receipt",
    "Resource",
    "Result",
    "Snapshot",
    "StepPlan",
)
