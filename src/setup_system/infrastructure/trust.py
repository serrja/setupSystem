"""Bind privileged execution to installed, protected launcher records."""

import hashlib
import os
import signal
import subprocess
from functools import partial
from pathlib import Path

import anyio
from anyio.abc import Process
from pydantic import SecretBytes, ValidationError
from setup_system_sdk.adapters.failure_reporting import failure_report
from setup_system_sdk.adapters.posix.system_paths import protected
from setup_system_sdk.adapters.process_logs import ProcessLog, diagnostic_directory
from setup_system_sdk.adapters.redaction import secret_values
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.enums.operation import CancellationPolicy, WorkerMethod
from setup_system_sdk.contracts.failures import FailureReport, OperationError, ProcessDetails
from setup_system_sdk.contracts.native_execution import (
    NativeFailureReply,
    NativeRequest,
    ProviderBinding,
)
from setup_system_sdk.contracts.native_execution import TrustedExecution as TrustedExecution
from setup_system_sdk.contracts.operations import Executor, Receipt, Snapshot, StepPlan
from setup_system_sdk.contracts.transport import LIMIT, ExecuteRequest
from setup_system_sdk.ports.process import ProcessPort, ProcessSpec


class TrustStore:
    def __init__(self, directory: Path | None) -> None:
        self.directory = directory

    def resolve(
        self,
        step: StepPlan,
        providers: dict[str, ProviderBinding] | None = None,
    ) -> TrustedExecution:
        record = self.resolve_handler(step.executor, step.handler)
        record.validate_providers(step, providers or {})
        return record

    def resolve_handler(self, executor: Executor, handler: str) -> TrustedExecution:
        if self.directory is None:
            raise OperationError(
                FailureReport(
                    code=ErrorCode.NATIVE_EXECUTOR_MISSING,
                    plugin_id=executor.plugin_id,
                    stage="native_authorization",
                    message=(
                        f"No protected registry is configured for {executor.plugin_id} "
                        f"{executor.version} ({executor.release_digest})."
                    ),
                    hint="Provision the matching platform executor and its protected registry.",
                )
            )
        path = self.directory / (executor.plugin_id + ".json")
        if not path.exists():
            raise OperationError(
                FailureReport(
                    code=ErrorCode.NATIVE_EXECUTOR_MISSING,
                    plugin_id=executor.plugin_id,
                    stage="native_authorization",
                    message=(
                        f"Missing native executor {executor.plugin_id} {executor.version} "
                        f"({executor.release_digest}) at {path}."
                    ),
                    hint="Provision the matching protected native executor.",
                )
            )
        protected(path, directory=False)
        with path.open("rb") as stream:
            raw = stream.read(512 * 1024 + 1)
        if len(raw) > 512 * 1024:
            raise ValueError("Oversized execution record")
        record = TrustedExecution.model_validate_json(raw)
        if (record.plugin_id, record.version, record.release_digest) != (
            executor.plugin_id,
            executor.version,
            executor.release_digest,
        ):
            raise OperationError(
                FailureReport(
                    code=ErrorCode.NATIVE_EXECUTOR_VERSION_MISMATCH,
                    plugin_id=executor.plugin_id,
                    stage="native_authorization",
                    message=(
                        f"Required {executor.plugin_id} {executor.version} "
                        f"({executor.release_digest}), installed {record.plugin_id} "
                        f"{record.version} ({record.release_digest})."
                    ),
                )
            )
        if handler not in record.allowed_handlers:
            raise ValueError(f"Handler {handler} has no grant in the installed execution record")
        for item, digest in [(record.launcher, record.launcher_sha256), *record.resources.items()]:
            if not item.is_absolute() or item.resolve() != item:
                raise ValueError("Invalid protected execution path")
            protected(item, directory=False)
            with item.open("rb") as content:
                if hashlib.file_digest(content, "sha256").hexdigest() != digest:
                    raise ValueError("Protected execution resource changed")
        if not os.access(record.launcher, os.X_OK):
            raise ValueError("Protected launcher is unavailable")
        return record


async def request_safe_boundary(child: Process) -> None:
    """Deliver the cancellation signal once the installed launcher can handle it."""
    status = Path("/proc") / str(child.pid) / "status"
    mask = 1 << (signal.SIGUSR1 - 1)
    while child.returncode is None:
        try:
            caught = next(
                line for line in status.read_text().splitlines() if line.startswith("SigCgt:")
            )
        except (OSError, StopIteration):
            # Let the executor finish if its signal disposition cannot be observed.
            break
        if int(caught.split()[1], 16) & mask:
            child.send_signal(signal.SIGUSR1)
            break
        await anyio.sleep(0.025)
    await child.wait()


class NativeLauncher:
    """Pass one approved step to the matching installed user-mode launcher."""

    def __init__(
        self, trust: TrustStore, runner: ProcessPort, *, prompt_timeout: float = 30
    ) -> None:
        self.trust = trust
        self.runner = runner
        self.prompt_timeout = prompt_timeout

    async def execute(
        self,
        record: TrustedExecution,
        snapshot: Snapshot,
        step: StepPlan,
        secret: SecretBytes,
        cancel: anyio.Event | None = None,
        providers: dict[str, ProviderBinding] | None = None,
    ) -> Receipt:
        if cancel is not None and cancel.is_set():
            raise ValueError("Authorization stopped before native execution")
        if self.trust.resolve(step, providers) != record:
            raise ValueError("The trusted execution record changed")
        response = secret.get_secret_value()
        if not 0 < len(response) <= 1024:
            raise ValueError("Invalid authorization response length")
        reader, writer = os.pipe2(os.O_CLOEXEC)
        try:
            with os.fdopen(writer, "wb") as stream:
                stream.write(response)
            base = ExecuteRequest(
                plugin_id=step.executor.plugin_id,
                executor=step.executor,
                action_id=snapshot.action_id,
                operation_id=snapshot.operation_id,
                method=WorkerMethod.EXECUTE,
                snapshot=snapshot,
                step_key=step.step_key,
            )
            request = (
                NativeRequest(**base.model_dump(), providers=providers or {})
                .model_dump_json()
                .encode()
            )
            if len(request) > LIMIT:
                raise ValueError("Native request exceeds the worker message limit")

            spec = ProcessSpec(
                (str(record.launcher), "--authorization-fd", str(reader)),
                env={
                    "PATH": "/usr/bin:/bin",
                    "LANG": "C.UTF-8",
                    "SETUP_SYSTEM_NATIVE_PROMPT_TIMEOUT": str(self.prompt_timeout),
                },
                cwd=Path("/"),
                stdin=subprocess.PIPE,
                pass_fds=(reader,),
                timeout=None,
                stdout_limit=LIMIT,
                cancellation=CancellationPolicy.SAFE_BOUNDARY,
                safe_boundary=request_safe_boundary,
            )
            log = ProcessLog(
                diagnostic_directory(),
                (
                    response.decode("utf-8", "replace"),
                    *secret_values(snapshot.model_dump()),
                ),
            )
            status: int | None = None
            try:
                result = await self.runner.run(
                    spec, request, cancel=cancel, stderr_sink=partial(log.drain, channel="stderr")
                )
                status = result.returncode
                if result.returncode:
                    try:
                        reported = NativeFailureReply.model_validate_json(result.stdout)
                    except ValidationError:
                        raise subprocess.CalledProcessError(
                            result.returncode, spec.argv, output=result.stdout
                        ) from None
                    raise OperationError(reported.report)
                receipt = Receipt.model_validate_json(result.stdout)
                receipt.validate_for(snapshot.operation_id, step)
                return receipt
            except Exception as exc:
                detail = failure_report(
                    exc,
                    stage="native_execution",
                    component=step.executor.plugin_id,
                    operation_id=snapshot.operation_id,
                    action_id=snapshot.action_id,
                    generation=step.executor.generation,
                    release_digest=step.executor.release_digest,
                    secrets=log.secrets,
                )
                recent = log.recent_output("stderr")
                if detail.process and recent and not detail.process.stderr:
                    detail = detail.model_copy(
                        update={"process": detail.process.model_copy(update={"stderr": recent})}
                    )
                elif detail.process is None and status is not None and status != 0:
                    detail = detail.model_copy(
                        update={
                            "process": ProcessDetails(
                                argv=spec.argv,
                                cwd=str(spec.cwd) if spec.cwd else None,
                                exit_code=status if status >= 0 else None,
                                signal=-status if status < 0 else None,
                                stderr=recent,
                            )
                        }
                    )
                raise OperationError(
                    detail.model_copy(
                        update={
                            "operation_id": snapshot.operation_id,
                            "plugin_id": step.executor.plugin_id,
                            "action_id": snapshot.action_id,
                            "generation": step.executor.generation,
                            "release_digest": step.executor.release_digest,
                            "logs": (*detail.logs, log.reference()),
                        }
                    )
                ) from exc
        finally:
            os.close(reader)
