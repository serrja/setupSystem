"""Small in-memory presentation boundary, not a persistent reporting system.

Callers must supply every known sensitive value before presenting an exception.
Pattern redaction is defense in depth, not a guarantee of detecting all secrets.
"""

from __future__ import annotations

import json
import subprocess
import traceback
from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict, ValidationError

from setup_system.sdk.processes import ProcessFailedError

from .redaction import clean, secret_values


class ErrorView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str
    fields: tuple[tuple[tuple[str | int, ...], str], ...] = ()


class ActionError(RuntimeError):
    def __init__(self, view: ErrorView) -> None:
        super().__init__(view.text)
        self.view = view


class Redactor:
    def __init__(self, secrets: Iterable[str] = ()) -> None:
        self._secrets = tuple(sorted({value for value in secrets if value}, key=len, reverse=True))

    def clean(self, text: str) -> str:
        return clean(text, self._secrets)


def present_error(error: Exception, redactor: Redactor) -> ErrorView:
    """Preserve cause/context and received process output without exception locals.

    Validation input values and ctx are intentionally omitted, including secret
    fields. No raw error reaches the UI through this API.
    """
    if isinstance(error, ActionError):
        return ErrorView(
            text=redactor.clean(error.view.text),
            fields=tuple((path, redactor.clean(text)) for path, text in error.view.fields),
        )
    sections: list[str] = []
    fields: list[tuple[tuple[str | int, ...], str]] = []
    seen: set[int] = set()

    def append_exception(current: BaseException) -> None:
        if id(current) in seen:
            sections.append("[Exception chain cycle omitted]")
            return
        seen.add(id(current))
        cause = current.__cause__
        context = current.__context__
        if cause is not None:
            append_exception(cause)
            sections.append("The above exception was the direct cause of the following exception:")
        elif context is not None and not current.__suppress_context__:
            append_exception(context)
            sections.append("During handling of the above exception, another exception occurred:")
        if current.__traceback__ is not None:
            sections.append("Traceback (most recent call last):")
            sections.extend(traceback.format_list(traceback.extract_tb(current.__traceback__)))
        if isinstance(current, ValidationError):
            details = current.errors(include_input=False, include_context=False, include_url=False)
            fields.extend((field["loc"], redactor.clean(field["msg"])) for field in details)
            message = json.dumps(
                details,
                ensure_ascii=False,
                indent=2,
            )
        else:
            message = str(current)
        sections.append(f"{type(current).__name__}: {message}")
        if isinstance(current, BaseExceptionGroup):
            for number, child in enumerate(current.exceptions, start=1):
                sections.append(f"Exception group item {number}:")
                append_exception(child)
        output: tuple[str | bytes | None, str | bytes | None]
        if isinstance(current, ProcessFailedError):
            output = current.result.stdout, current.result.stderr
        elif isinstance(current, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
            output = current.stdout, current.stderr
        else:
            output = None, None
        for label, payload in zip(("stdout", "stderr"), output, strict=True):
            if payload is not None:
                sections.append(f"{label} (UTF-8, invalid bytes escaped):")
                sections.append(
                    payload.decode("utf-8", errors="backslashreplace")
                    if isinstance(payload, bytes)
                    else payload
                )

    append_exception(error)
    return ErrorView(text=redactor.clean("\n".join(sections)), fields=tuple(fields))


__all__ = ["ActionError", "ErrorView", "Redactor", "present_error", "secret_values"]
