"""Inputs for configuring a Codex project."""

from __future__ import annotations

from setup_system_plugin_codex.models.policy_source import PolicySource
from setup_system_plugin_codex.models.project import Project


class ProjectConfiguration(Project):
    instructions: PolicySource | None = None
