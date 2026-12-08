"""Native absolute paths without filesystem access or expansion."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, TypeAdapter

from setup_system.sdk.errors import ERROR_PATH_MUST_BE_ABSOLUTE, invalid


def require_absolute(value: Path) -> Path:
    if not value.is_absolute():
        raise invalid(ERROR_PATH_MUST_BE_ABSOLUTE)
    return value


PathAbs = Annotated[Path, AfterValidator(require_absolute)]
absolute_path = TypeAdapter[PathAbs](PathAbs)
