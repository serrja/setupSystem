"""Validate a package-tool version policy with packaging."""

from __future__ import annotations

from typing import Annotated

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from pydantic import AfterValidator

from setup_system.errors.catalog import ERROR_PACKAGE_TOOL_VERSION_UNSUPPORTED
from setup_system.sdk.errors import invalid


def _specifier(value: str) -> str:
    try:
        if not SpecifierSet(value):
            raise invalid(ERROR_PACKAGE_TOOL_VERSION_UNSUPPORTED)
    except InvalidSpecifier:
        raise invalid(ERROR_PACKAGE_TOOL_VERSION_UNSUPPORTED) from None
    return value


VersionSpecifier = Annotated[str, AfterValidator(_specifier)]
