"""Validated Debian capability requests and authorization limits."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from setup_system_debian_platform.packages import ServiceAction

from setup_plugin_debian.adapters.apt import PackageName
from setup_system.sdk.plugins import Identifier, Inputs, LifecycleAction, Resource, Values


class PackageRequest(Inputs):
    consumer: Identifier
    action: (
        Literal[LifecycleAction.INSTALL, LifecycleAction.UPDATE, LifecycleAction.UNINSTALL]
        | ServiceAction
    )
    inventory: tuple[PackageName, ...] = Field(default=(), max_length=64)
    inputs: Values = Field(default_factory=dict)
    evidence: tuple[Resource, ...] | None = None
