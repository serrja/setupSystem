"""Convert adapter exceptions to safe, transportable diagnostics."""

from __future__ import annotations

import asyncio
import subprocess
from uuid import UUID, uuid4

import httpx
from pydantic import ValidationError

from setup_system_sdk.adapters.downloads import network_failure
from setup_system_sdk.adapters.redaction import arguments, clean
from setup_system_sdk.contracts.enums.errors import DownloadFailure, ErrorCode
from setup_system_sdk.contracts.failures import (
    Cause,
    FailureReport,
    HTTPDetails,
    OperationError,
    ProcessDetails,
)
from setup_system_sdk.ports.download import DownloadError


def _output(data: str | bytes | None, secrets: tuple[str, ...]) -> str:
    text = data.decode(errors="replace") if isinstance(data, bytes) else data
    return clean(text or "", secrets)


def _message(error: BaseException, secrets: tuple[str, ...]) -> str:
    if isinstance(error, ValidationError):
        return "\n".join(
            f"{'.'.join(map(str, item['loc']))}: {clean(item['msg'], secrets)}"
            for item in error.errors(include_input=False, include_context=False, include_url=False)
        )
    if isinstance(error, subprocess.CalledProcessError):
        return f"Command exited with status {error.returncode}"
    if isinstance(error, subprocess.TimeoutExpired):
        return f"Command timed out after {error.timeout} seconds"
    return clean(str(error), secrets) or type(error).__name__


def _cause(error: BaseException, seen: set[int], secrets: tuple[str, ...]) -> Cause:
    frames = []
    frame = error.__traceback__
    while frame:
        code = frame.tb_frame.f_code
        frames.append(clean(f"{code.co_filename}:{frame.tb_lineno} in {code.co_name}", secrets))
        frame = frame.tb_next
    seen = {*seen, id(error)}
    children = list(error.exceptions) if isinstance(error, BaseExceptionGroup) else []
    prior = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
    if prior is not None:
        children.append(prior)
    causes = tuple(_cause(child, seen, secrets) for child in children if id(child) not in seen)
    if (
        isinstance(error, OperationError)
        and error.detail.cause
        and error.detail.cause not in causes
    ):
        safe = sanitized(error.detail, secrets).cause
        if safe:
            causes += (safe,)
    return Cause(
        exception=type(error).__name__,
        message=_message(error, secrets),
        frames=tuple(frames),
        causes=causes,
    )


def _exceptions(error: BaseException, seen: set[int]) -> list[BaseException]:
    if id(error) in seen or isinstance(error, asyncio.CancelledError):
        return []
    seen.add(id(error))
    found = [] if isinstance(error, BaseExceptionGroup) else [error]
    if isinstance(error, BaseExceptionGroup):
        for child in error.exceptions:
            found.extend(_exceptions(child, seen))
    parent = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
    if parent:
        found.extend(_exceptions(parent, seen))
    return found


def sanitized(report: FailureReport, secrets: tuple[str, ...]) -> FailureReport:
    process = report.process
    if process:
        argv, extra = arguments(process.argv)
        secrets += extra
        process = process.model_copy(
            update={
                "argv": tuple(clean(arg, secrets) for arg in argv),
                "cwd": clean(process.cwd, secrets) if process.cwd else None,
                "stdout": clean(process.stdout, secrets),
                "stderr": clean(process.stderr, secrets),
            }
        )

    def redact_cause(cause: Cause) -> Cause:
        return Cause(
            exception=clean(cause.exception, secrets),
            message=clean(cause.message, secrets),
            frames=tuple(clean(frame, secrets) for frame in cause.frames),
            causes=tuple(redact_cause(child) for child in cause.causes),
        )

    return report.model_copy(
        update={
            "message": clean(report.message, secrets),
            "stage": clean(report.stage, secrets) if report.stage else None,
            "plugin_id": clean(report.plugin_id, secrets) if report.plugin_id else None,
            "action_id": clean(report.action_id, secrets) if report.action_id else None,
            "generation": clean(report.generation, secrets) if report.generation else None,
            "field": tuple(
                clean(part, secrets) if isinstance(part, str) else part for part in report.field
            ),
            "http": report.http.model_copy(update={"host": clean(report.http.host, secrets)})
            if report.http and report.http.host
            else report.http,
            "hint": clean(report.hint, secrets) if report.hint else None,
            "recovery": clean(report.recovery, secrets) if report.recovery else None,
            "cause": redact_cause(report.cause) if report.cause else None,
            "process": process,
            "related": tuple(sanitized(item, secrets) for item in report.related),
        }
    )


def failure_report(
    failure: BaseException,
    *,
    stage: str,
    operation_id: UUID | None = None,
    component: str | None = None,
    action_id: str | None = None,
    generation: str | None = None,
    release_digest: str | None = None,
    secrets: tuple[str, ...] = (),
    default_code: ErrorCode = ErrorCode.INTERNAL_ERROR,
) -> FailureReport:
    leaves = _exceptions(failure, set())
    if not leaves:
        raise asyncio.CancelledError from failure
    typed = (
        OperationError,
        DownloadError,
        httpx.HTTPError,
        ValidationError,
        ModuleNotFoundError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        PermissionError,
    )
    err = next((item for cls in typed for item in leaves if isinstance(item, cls)), leaves[0])
    if isinstance(err, OperationError):
        report = sanitized(err.detail, secrets)
    else:
        code = default_code
        field: tuple[str | int, ...] = ()
        process = None
        http = None
        if isinstance(err, DownloadError):
            code = (
                ErrorCode.INTEGRITY_MISMATCH
                if err.kind is DownloadFailure.DIGEST
                else ErrorCode.DOWNLOAD_FAILED
            )
            http = HTTPDetails(kind=err.kind, host=err.host, status=err.status)
        elif isinstance(err, (httpx.HTTPStatusError, httpx.RequestError)):
            code = ErrorCode.DOWNLOAD_FAILED
            try:
                host = err.request.url.host
            except RuntimeError:
                # HTTPX permits constructing a transport exception before binding a request.
                host = None
            http = HTTPDetails(
                kind=DownloadFailure.HTTP
                if isinstance(err, httpx.HTTPStatusError)
                else network_failure(err),
                host=host,
                status=err.response.status_code if isinstance(err, httpx.HTTPStatusError) else None,
            )
        elif isinstance(err, ValidationError):
            code = ErrorCode.INVALID_INPUT
            field = err.errors(include_input=False, include_context=False)[0]["loc"]
        elif isinstance(err, ModuleNotFoundError):
            code = ErrorCode.DEPENDENCY_MISSING
        elif isinstance(err, PermissionError):
            code = ErrorCode.AUTHORIZATION
        elif isinstance(err, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
            raw = err.cmd if not isinstance(err.cmd, (str, bytes)) else [err.cmd]
            argv, arguments_to_hide = arguments(tuple(str(arg) for arg in raw))
            secrets += arguments_to_hide
            status = err.returncode if isinstance(err, subprocess.CalledProcessError) else None
            code = ErrorCode.PROCESS_TIMEOUT if status is None else ErrorCode.PROCESS_FAILED
            process = ProcessDetails(
                argv=argv,
                exit_code=status if status is not None and status >= 0 else None,
                signal=-status if status is not None and status < 0 else None,
                timeout=err.timeout if isinstance(err, subprocess.TimeoutExpired) else None,
                stdout=_output(err.stdout, secrets),
                stderr=_output(err.stderr, secrets),
            )
        report = FailureReport(
            code=code, message=_message(err, secrets), field=field, process=process, http=http
        )
    if isinstance(failure, BaseExceptionGroup):
        children = tuple(
            failure_report(child, stage=stage, secrets=secrets, default_code=default_code)
            for child in failure.exceptions
            if not isinstance(child, asyncio.CancelledError)
            and _exceptions(child, set())
            and err not in _exceptions(child, set())
        )
        report = report.model_copy(update={"related": (*report.related, *children)})
    return report.model_copy(
        update={
            "stage": report.stage or stage,
            "operation_id": report.operation_id or operation_id,
            "diagnostic_id": report.diagnostic_id or uuid4(),
            "plugin_id": report.plugin_id or component,
            "action_id": report.action_id or action_id,
            "generation": report.generation or generation,
            "release_digest": report.release_digest or release_digest,
            "cause": report.cause
            if failure is err and report.cause
            else _cause(failure, set(), secrets),
        }
    )


def describe_causes(cause: Cause) -> str:
    lines = ["Causes"]

    def visit(item: Cause, indent: str) -> None:
        lines.append(f"{indent}{item.exception}: {item.message}")
        for child in item.causes:
            visit(child, indent + "  ")

    visit(cause, "")
    return "\n".join(lines)


def describe_traceback(cause: Cause) -> str:
    lines = ["Traceback"]

    def trace(item: Cause, indent: str) -> None:
        lines.append(f"{indent}{item.exception}: {item.message}")
        lines.extend(f"{indent}  {frame}" for frame in item.frames)
        for child in item.causes:
            trace(child, indent + "  ")

    trace(cause, "")
    return "\n".join(lines)


def describe_failure(detail: FailureReport, *, include_traceback: bool = True) -> str:
    lines = [f"Error [{detail.code.value}] {detail.message}"]
    for title, value in (
        ("Stage", detail.stage),
        ("Plugin", detail.plugin_id),
        ("Action", detail.action_id),
        ("Operation", detail.operation_id),
        ("Generation", detail.generation),
        ("Release digest", detail.release_digest),
        ("Cancellation requested", "yes" if detail.cancelled else None),
        ("Field", ".".join(map(str, detail.field))),
        ("Outcome", detail.outcome),
        ("Recovery", detail.recovery),
        ("Next", detail.hint),
    ):
        if value:
            lines.append(f"{title}: {value}")
    if detail.http:
        http = detail.http
        lines.append(
            "HTTP: "
            + " ".join(str(v) for v in (http.kind, http.status, http.host) if v is not None)
        )
    if detail.process:
        item = detail.process
        import shlex

        lines.append("Command: " + shlex.join(item.argv))
        for label, process_value in (
            ("Directory", item.cwd),
            ("Exit code", item.exit_code),
            ("Signal", item.signal),
            ("Timeout (seconds)", item.timeout),
        ):
            if process_value is not None:
                lines.append(f"{label}: {process_value}")
        for label, value in (("stdout", item.stdout), ("stderr", item.stderr)):
            if value:
                lines.extend((label, value))

    if detail.cause and include_traceback:
        lines.append(describe_traceback(detail.cause))
    if detail.diagnostic_id:
        lines.append(f"Diagnostic ID: {detail.diagnostic_id}")
    return "\n".join(lines)
