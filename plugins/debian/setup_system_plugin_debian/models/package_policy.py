"""Validated package records consumed by the Debian APT backend."""

from __future__ import annotations

from typing import Self

from pydantic import Field, model_validator

from setup_system.sdk.errors import SetupError
from setup_system.sdk.plugins import Inputs, LifecycleAction, Resource, ResourceEffect
from setup_system_plugin_debian.errors.apt_sources import ERROR_APT_ACTION_UNAPPROVED
from setup_system_plugin_debian.models.debian_release import DebianRelease
from setup_system_plugin_debian.models.idle_requirement import IdleRequirement
from setup_system_plugin_debian.types.package_name import PackageName


class Packages(Inputs):
    names: tuple[PackageName, ...] = Field(max_length=64)
    retired_names: tuple[PackageName, ...] = Field(default=(), max_length=64)
    backports: tuple[PackageName, ...] = ()
    requires_chatgpt_source: bool = False
    release: DebianRelease | None = None
    requires_idle: IdleRequirement | None = None
    removal_guard: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,47}\.py$")
    service: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]+\.service$")

    @model_validator(mode="after")
    def distinct_sources(self) -> Self:
        if not self.names and (not self.retired_names or self.release or self.service):
            raise ValueError("A removal-only package catalog requires retired package names")
        if (
            len(self.names) != len(set(self.names))
            or len(self.retired_names) != len(set(self.retired_names))
            or set(self.names).intersection(self.retired_names)
            or len(self.backports) != len(set(self.backports))
            or set(self.backports) - set(self.names)
            or (self.release and self.backports)
        ):
            raise ValueError("Package names and optional backports must be unique and reviewed")
        return self

    def validate_action(self, action: str) -> None:
        if self.requires_chatgpt_source and action != LifecycleAction.INSTALL:
            raise SetupError(ERROR_APT_ACTION_UNAPPROVED)

    def accepts_removal(self, name: str) -> bool:
        return name in self.names or name in self.retired_names

    def check_retired_selection(self, rows: list[Resource]) -> None:
        if (
            len(rows) != 1
            or rows[0].identity not in self.retired_names
            or rows[0].effect != ResourceEffect.REMOVE
        ):
            raise ValueError("Select exactly one reviewed retired package")

    def candidates(self) -> list[str]:
        return [
            name + "/trixie-backports" if name in self.backports else name for name in self.names
        ]
