"""Validated, open extension identities from Python distribution metadata."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator

from setup_system.sdk.errors import ERROR_PLUGIN_IDENTIFIER_INVALID, invalid

_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*")


def validate_plugin_id(value: str) -> str:
    if len(value) > 64 or _PATTERN.fullmatch(value) is None:
        raise invalid(ERROR_PLUGIN_IDENTIFIER_INVALID)
    return value


PluginId = Annotated[str, AfterValidator(validate_plugin_id)]
