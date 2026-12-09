"""Failures in application review, authorization and operation state."""

from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors.models.error_definition import ErrorDefinition

ERROR_ACTION_UNKNOWN = ErrorDefinition(
    code="ACTION_UNKNOWN", area=ErrorArea.PLUGIN_LOAD, message="The action is not registered"
)
ERROR_PLUGIN_DISABLED = ErrorDefinition(
    code="PLUGIN_DISABLED",
    area=ErrorArea.PLUGIN_ACTION,
    message="The selected extension is disabled",
)
ERROR_ACTION_IN_PROGRESS = ErrorDefinition(
    code="ACTION_IN_PROGRESS",
    area=ErrorArea.PLUGIN_ACTION,
    message="Wait for the current action to finish",
)
ERROR_ACTION_NO_LONGER_CURRENT = ErrorDefinition(
    code="ACTION_NO_LONGER_CURRENT",
    area=ErrorArea.PLUGIN_ACTION,
    message="The requested action is no longer current",
)
ERROR_ACTION_NOT_READY = ErrorDefinition(
    code="ACTION_NOT_READY",
    area=ErrorArea.PLUGIN_ACTION,
    message="Review an executable action before applying it",
)
ERROR_PLAN_CHANGED = ErrorDefinition(
    code="PLAN_CHANGED",
    area=ErrorArea.PLUGIN_ACTION,
    message="Inputs, settings or current system facts changed. Review a new preview.",
)
ERROR_READBACK_SCOPE = ErrorDefinition(
    code="READBACK_SCOPE",
    area=ErrorArea.PLUGIN_ACTION,
    message="Readback included resources outside the reviewed plan",
)
ERROR_DECLARED_PERMISSION_REQUIRED = ErrorDefinition(
    code="DECLARED_PERMISSION_REQUIRED",
    area=ErrorArea.AUTHORIZATION,
    message="The capability or permission was not declared by the reviewed action",
)
ERROR_AUTHORIZATION_UNAVAILABLE = ErrorDefinition(
    code="AUTHORIZATION_UNAVAILABLE",
    area=ErrorArea.AUTHORIZATION,
    message="Install and enable a system authorization provider",
)
ERROR_NATIVE_STEP_SCOPE = ErrorDefinition(
    code="NATIVE_STEP_SCOPE",
    area=ErrorArea.AUTHORIZATION,
    message="The native step falls outside the confirmed action or provider permissions",
)
