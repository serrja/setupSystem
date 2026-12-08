"""Convert exceptions and process results to plain, redacted diagnostic data."""

from __future__ import annotations

import re
import subprocess
import sys
import traceback
from collections.abc import Iterable

from pydantic import ValidationError

from setup_system.diagnostics.redaction import clean
from setup_system.sdk.enums.error_area import ErrorArea
from setup_system.sdk.errors import SetupError
from setup_system.sdk.errors.action import ActionError
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.sdk.processes import ProcessFailedError

_VALIDATION_INPUT = re.compile(r"(\[type=[a-zA-Z0-9_]+), input_value=[^\n]*")
_FAILURE = "DIAGNOSTIC_SANITIZATION_FAILED: The error could not be displayed safely."


class Redactor:
    def __init__(self, secrets: Iterable[str] = ()) -> None:
        self._secrets = tuple(sorted({value for value in secrets if value}, key=len, reverse=True))

    def clean(self, text: str) -> str:
        try:
            return clean(text, self._secrets)
        except Exception:
            return _FAILURE


def _process_text(payload: str | bytes) -> str:
    return (
        payload.decode("utf-8", errors="backslashreplace")
        if isinstance(payload, bytes)
        else payload
    )


def present_error(error: Exception, redactor: Redactor) -> ErrorReport:
    if isinstance(error, ActionError):
        return error.view.model_copy(
            update={
                "text": redactor.clean(error.view.text),
                "fields": tuple((path, redactor.clean(text)) for path, text in error.view.fields),
            }
        )
    code = None
    area = None
    fields: tuple[tuple[tuple[str | int, ...], str], ...] = ()
    if isinstance(error, SetupError):
        code, area = error.definition.code, error.definition.area
    if isinstance(error, ValidationError):
        details = error.errors(include_input=False, include_context=False, include_url=False)
        fields = tuple(
            (
                tuple(
                    redactor.clean(part) if isinstance(part, str) else part for part in field["loc"]
                ),
                redactor.clean(field["msg"]),
            )
            for field in details
        )
        code, area = "VALIDATION_FAILED", ErrorArea.INPUT_VALIDATION

    parsed = traceback.TracebackException.from_exception(
        error, capture_locals=False, max_group_depth=sys.maxsize, max_group_width=sys.maxsize
    )
    text = _VALIDATION_INPUT.sub(r"\1]", "".join(parsed.format(chain=True)))
    if code is not None and area is not None:
        text = f"{code} ({area.value})\n\n{text}"
    if isinstance(error, ProcessFailedError):
        text += f"\nExit status of child process: {error.result.returncode}\n"
        stdout, stderr = error.result.stdout, error.result.stderr
    elif isinstance(error, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
        stdout, stderr = error.stdout, error.stderr
    else:
        stdout = stderr = None
    if stdout is not None:
        text += f"\nstdout\n{_process_text(stdout)}"
    if stderr is not None:
        text += f"\nstderr\n{_process_text(stderr)}"
    return ErrorReport(text=redactor.clean(text), code=code, area=area, fields=fields)
