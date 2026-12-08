"""Names compatible with the wheel standard and safe as a native basename."""

from __future__ import annotations

import re
from typing import Annotated

from packaging.utils import InvalidWheelFilename, parse_wheel_filename
from pydantic import AfterValidator

from setup_system.errors.catalog import ERROR_DOWNLOAD_WHEEL_FILENAME_INVALID
from setup_system.sdk.errors import invalid

_SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", re.IGNORECASE)


def _wheel_filename(value: str) -> str:
    if _SAFE.fullmatch(value) is None or _RESERVED.fullmatch(value.partition(".")[0]):
        raise invalid(ERROR_DOWNLOAD_WHEEL_FILENAME_INVALID)
    try:
        parse_wheel_filename(value)
    except InvalidWheelFilename:
        raise invalid(ERROR_DOWNLOAD_WHEEL_FILENAME_INVALID) from None
    return value


WheelFilename = Annotated[str, AfterValidator(_wheel_filename)]
