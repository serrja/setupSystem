"""Public extension definitions, action handlers and call data."""

from __future__ import annotations

from setup_system.sdk._validation import ActionId, Identifier, Values
from setup_system.sdk.enums import (
    ActionMode,
    CancellationPolicy,
    FileResourceKind,
    LifecycleAction,
    Outcome,
    ResourceEffect,
    ResourceOwnership,
)
from setup_system.sdk.enums.storage_scope import StorageScope
from setup_system.sdk.models import (
    Action,
    Plan,
    Requirement,
    Resource,
    Result,
    StepPlan,
    StepReview,
)
from setup_system.sdk.models.contract_model import ContractModel
from setup_system.sdk.models.inputs import Inputs

from .bindings import ActionCall, bounded, bounded_method, local_action
from .constraints import Digest, FileMode, FrozenMap
from .context import Plugin, PluginContext, ProviderCalls, require_context
from .forms import form_schema
from .registry import ActionDefinition, CapabilityHandler, PluginDefinition

__all__ = (
    "Action",
    "ActionCall",
    "ActionDefinition",
    "ActionId",
    "ActionMode",
    "CancellationPolicy",
    "CapabilityHandler",
    "ContractModel",
    "Digest",
    "FileMode",
    "FileResourceKind",
    "FrozenMap",
    "Identifier",
    "Inputs",
    "LifecycleAction",
    "Outcome",
    "Plan",
    "Plugin",
    "PluginContext",
    "PluginDefinition",
    "ProviderCalls",
    "Requirement",
    "Resource",
    "ResourceEffect",
    "ResourceOwnership",
    "Result",
    "StepPlan",
    "StepReview",
    "StorageScope",
    "Values",
    "bounded",
    "bounded_method",
    "form_schema",
    "local_action",
    "require_context",
)
