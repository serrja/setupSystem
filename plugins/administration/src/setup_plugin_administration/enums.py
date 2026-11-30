from enum import StrEnum


class PluginAction(StrEnum):
    GRANT_SUDO = "grant-sudo"
    VERIFY_SUDO = "verify-sudo"


class ResourceKind(StrEnum):
    POLICY_CHECK = "policy-check"
    GROUP_MEMBERSHIP = "group-membership"
