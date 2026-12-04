"""Supervise one pinned worker and route its bounded protocol exchange."""

import os
import subprocess
import sys
from collections.abc import Awaitable, Callable, Iterator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import anyio
from anyio.abc import ByteReceiveStream, Process
from anyio.streams.buffered import BufferedByteReceiveStream
from setup_system_sdk.adapters.failure_reporting import failure_report
from setup_system_sdk.adapters.posix.environment import session_environment, ssh_socket
from setup_system_sdk.adapters.process_logs import ProcessLog, diagnostic_directory
from setup_system_sdk.adapters.redaction import clean, secret_values
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.enums.operation import CancellationPolicy, WorkerMethod, WorkerMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.failures import FailureReport, OperationError, ProcessDetails
from setup_system_sdk.contracts.operations import ActionEvent, Receipt
from setup_system_sdk.contracts.transport import (
    LIMIT,
    REQUESTS,
    ExecuteReply,
    FailureReply,
    InspectReply,
    ReadbackReply,
    Reply,
    ReplyBody,
    Request,
    RequestBody,
    StepRequest,
    UpgradeSettingsRequest,
    VerifyReply,
    requested_action,
)
from setup_system_sdk.ports.process import ProcessPort, ProcessSpec
from setup_system_sdk.runtime.context import ProviderCall
from setup_system_sdk.runtime.protocol import (
    HEARTBEAT_CODE,
    CancelMessage,
    EventMessage,
    Exchange,
    Message,
    ProviderCallMessage,
    ProviderReplyMessage,
    ReplyMessage,
    RequestMessage,
)

from setup_system.domain.releases import Activation
from setup_system.infrastructure.plugins.lifecycle import generation, generation_lock
from setup_system.journal import Journal


class ProtocolPipe(ByteReceiveStream):
    def __init__(self, descriptor: int) -> None:
        self.descriptor = descriptor

    async def receive(self, max_bytes: int = 65536) -> bytes:
        await anyio.wait_readable(self.descriptor)
        data = os.read(self.descriptor, max_bytes)
        if not data:
            raise anyio.EndOfStream
        return data

    async def aclose(self) -> None:
        os.close(self.descriptor)


@dataclass
class WorkerExit:
    spec: ProcessSpec | None = None
    child: Process | None = None
    idle_timeout: float | None = None


@contextmanager
def transport_errors(request: Request, log: ProcessLog, execution: WorkerExit) -> Iterator[None]:
    try:
        yield
    except Exception as exc:
        timed_out = isinstance(exc, TimeoutError) or (
            isinstance(exc, ExceptionGroup) and exc.subgroup(TimeoutError) is not None
        )
        report = failure_report(
            exc,
            stage=request.method.value,
            operation_id=request.operation_id,
            component=request.plugin_id,
            action_id=requested_action(request),
            generation=request.executor.generation if request.executor else None,
            release_digest=request.executor.release_digest if request.executor else None,
            secrets=log.secrets,
            default_code=ErrorCode.WORKER_TIMEOUT if timed_out else ErrorCode.WORKER_FAILED,
        )
        if report.process is None and execution.spec and execution.child:
            status = execution.child.returncode
            spec = execution.spec
            report = report.model_copy(
                update={
                    "process": ProcessDetails(
                        argv=tuple(clean(arg, log.secrets) for arg in spec.argv),
                        cwd=clean(str(spec.cwd), log.secrets) if spec.cwd else None,
                        exit_code=status if status is not None and status >= 0 else None,
                        signal=-status if status is not None and status < 0 else None,
                        timeout=(
                            execution.idle_timeout
                            if execution.idle_timeout is not None
                            else spec.timeout
                        )
                        if timed_out
                        else None,
                        stdout=log.recent_output("stdout"),
                        stderr=log.recent_output("stderr"),
                    )
                }
            )
        if log.written or log.missing:
            report = report.model_copy(update={"logs": (*report.logs, log.reference())})
        raise OperationError(report) from exc


class WorkerClient:
    def __init__(
        self,
        runner: ProcessPort,
        timeout: float,
        journal: Journal | None = None,
        *,
        terminal_timeout: float = 900,
        idle_timeout: float = 90,
        grace: float = 5,
    ) -> None:
        self.runner = runner
        self.timeout = timeout
        self.journal = journal
        self.terminal_timeout = terminal_timeout
        self.idle_timeout = idle_timeout
        self.grace = grace

    async def call[R: ReplyBody](
        self,
        release: Activation,
        request: RequestBody[R],
        *,
        execute: bool = False,
        route: ProviderCall | None = None,
        native: Callable[[], Awaitable[Receipt]] | None = None,
        emit: Callable[[ActionEvent], Awaitable[None]] | None = None,
        cancel: anyio.Event | None = None,
    ) -> R:
        submitted = request
        return submitted.response(
            await self._exchange(
                release,
                REQUESTS.validate_python(request),
                execute=execute,
                route=route,
                native=native,
                emit=emit,
                cancel=cancel,
            )
        )

    async def _exchange(
        self,
        release: Activation,
        request: Request,
        *,
        execute: bool,
        route: ProviderCall | None,
        native: Callable[[], Awaitable[Receipt]] | None,
        emit: Callable[[ActionEvent], Awaitable[None]] | None,
        cancel: anyio.Event | None,
    ) -> Reply:
        if execute != (request.method == WorkerMethod.EXECUTE):
            raise ValueError("The request is forbidden in this dispatch mode")
        identity = release.executor
        if request.plugin_id != identity.plugin_id or (
            request.executor and request.executor != identity
        ):
            raise ValueError("Worker identity changed")
        request = request.model_copy(
            update={"executor": identity, "operation_id": request.operation_id or uuid4()}
        )
        step = request.confirmed_step() if isinstance(request, StepRequest) else None
        guarded = bool(execute and step and step.cancellation is CancellationPolicy.SAFE_BOUNDARY)
        env = session_environment(release.manifest.session_fields)
        env.update(
            {
                "SETUP_SYSTEM_WORKER_QUERY_TIMEOUT": str(self.timeout),
                "SETUP_SYSTEM_WORKER_TERMINAL_TIMEOUT": str(self.terminal_timeout),
                "SETUP_SYSTEM_WORKER_GRACE": str(self.grace),
            }
        )
        if any(
            a.id == requested_action(request) and Permission.ACCOUNT_KEYS in a.permissions
            for a in release.manifest.actions
        ):
            env.update(ssh_socket())
        env.update(
            {
                name: os.environ[name]
                for name in release.manifest.environment_fields
                if name in os.environ
            }
        )
        exchange = Exchange(uuid4())
        log = ProcessLog(
            self.journal.folder if self.journal else diagnostic_directory(),
            secret_values((request.model_dump(), env)),
            identifier=exchange.request_id,
        )
        execution = WorkerExit()
        with transport_errors(request, log, execution), ExitStack() as channels:
            protocol_read, protocol_write = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
            channels.callback(os.close, protocol_read)
            inherited = channels.enter_context(os.fdopen(protocol_write, "wb", buffering=0))
            stream = BufferedByteReceiveStream(ProtocolPipe(protocol_read))
            reader = None
            writer = None
            if native is not None:
                if not execute:
                    raise ValueError("Native channel requested for a query")
                reader, descriptor = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
                channels.callback(os.close, reader)
                writer = channels.enter_context(os.fdopen(descriptor, "wb", buffering=0))
            write_lock = anyio.Lock()

            async def request_stop(child: Process) -> None:
                if child.stdin:
                    with (
                        anyio.move_on_after(self.grace),
                        suppress(
                            OSError,
                            ValueError,
                            anyio.BrokenResourceError,
                            anyio.ClosedResourceError,
                        ),
                    ):
                        async with write_lock:
                            await child.stdin.send(
                                exchange.encode(CancelMessage(request_id=exchange.request_id))
                            )

            async def shutdown(child: Process) -> None:
                await request_stop(child)
                if writer:
                    writer.close()
                if child.stdin:
                    await child.stdin.aclose()

                async def drain() -> None:
                    async for _ in stream:
                        pass

                async with anyio.create_task_group() as draining:
                    draining.start_soon(drain)
                    if not guarded:
                        with anyio.move_on_after(self.grace):
                            await child.wait()
                        if child.returncode is None:
                            with suppress(ProcessLookupError):
                                child.terminate()
                    await child.wait()

            spec = ProcessSpec(
                (
                    sys.executable,
                    "-I",
                    "-B",
                    str(Path(__file__).with_name("supervise.py")),
                    str(self.grace),
                    str(reader if reader is not None else -1),
                    str(protocol_write),
                    str(0 if guarded else os.getpid()),
                    str(release.python),
                    "-I",
                    "-B",
                    "-m",
                    "setup_system_sdk.runtime.worker",
                    WorkerMode.EXECUTE
                    if execute
                    else WorkerMode.UPGRADE
                    if isinstance(request, UpgradeSettingsRequest)
                    else WorkerMode.QUERY,
                    str(protocol_write),
                    *([str(reader)] if reader is not None else []),
                ),
                cwd=release.resources,
                env=env,
                stdin=subprocess.PIPE,
                timeout=None if execute else self.timeout,
                grace=self.grace,
                cancellation=CancellationPolicy.SAFE_BOUNDARY,
                safe_boundary=shutdown,
                pass_fds=(protocol_write,) if reader is None else (protocol_write, reader),
            )
            with generation_lock(generation(release), exclusive=False):
                execution.spec = spec
                async with self.runner.open(spec) as process:
                    execution.child = process.process
                    inherited.close()
                    assert process.stdin and process.stdout and process.stderr
                    output = process.stdin

                    async def send(message: Message) -> None:
                        async with write_lock:
                            await output.send(exchange.encode(message))

                    async def cancel_worker(event: anyio.Event) -> None:
                        await event.wait()
                        await request_stop(process.process)
                        if not guarded:
                            await anyio.sleep(self.grace)
                            with suppress(ProcessLookupError):
                                process.process.terminate()

                    async with anyio.create_task_group() as drains:
                        drains.start_soon(log.drain, process.stdout, "stdout")
                        drains.start_soon(log.drain, process.stderr, "stderr")
                        try:
                            await send(
                                RequestMessage(request_id=exchange.request_id, payload=request)
                            )
                            async with anyio.create_task_group() as tasks:
                                if cancel:
                                    tasks.start_soon(cancel_worker, cancel)
                                while True:
                                    try:
                                        with anyio.fail_after(
                                            None if execute else self.idle_timeout
                                        ):
                                            frame = await stream.receive_until(b"\n", LIMIT)
                                    except TimeoutError as error:
                                        execution.idle_timeout = self.idle_timeout
                                        raise TimeoutError(
                                            "Worker sent no protocol message for "
                                            f"{self.idle_timeout:g} seconds"
                                        ) from error
                                    message = exchange.decode(frame + b"\n")
                                    if isinstance(message, ReplyMessage):
                                        reply = message.payload
                                        await output.aclose()
                                        async for _ in stream:
                                            raise ValueError("Worker sent data after its reply")
                                        if await process.process.wait() != 0:
                                            raise ValueError("Worker terminated before completion")
                                        tasks.cancel_scope.cancel()
                                        break
                                    if isinstance(message, EventMessage):
                                        if message.payload.message_code == HEARTBEAT_CODE:
                                            continue
                                        if message.payload.message_code == "authorize":
                                            if native is None or writer is None:
                                                raise ValueError(
                                                    "Unapproved native authorization event"
                                                )
                                            launch, native = native, None
                                            evidence = await launch()
                                            data = memoryview(evidence.model_dump_json().encode())
                                            if len(data) > LIMIT:
                                                raise ValueError("Oversized receipt")
                                            while data:
                                                await anyio.wait_writable(writer.fileno())
                                                data = data[os.write(writer.fileno(), data) :]
                                            writer.close()
                                        if self.journal and request.operation_id:
                                            await self.journal.emit(
                                                request.operation_id, identity, message.payload
                                            )
                                        if emit:
                                            await emit(message.payload)
                                        continue
                                    if (
                                        not isinstance(message, ProviderCallMessage)
                                        or route is None
                                    ):
                                        raise ValueError("Unexpected message from the worker")
                                    result = await route(
                                        message.payload.method, message.payload.request
                                    )
                                    await send(
                                        ProviderReplyMessage(
                                            request_id=exchange.request_id,
                                            call_id=message.call_id,
                                            payload=result,
                                        )
                                    )
                        except BaseException:
                            await process.cancel()
                            raise

            def verify_logs(report: FailureReport) -> None:
                if any(item.identifier != exchange.request_id for item in report.logs):
                    raise ValueError("Worker referenced a diagnostic stream outside its exchange")
                for related in report.related:
                    verify_logs(related)

            if isinstance(reply, FailureReply):
                verify_logs(reply.error)
                raise OperationError(reply.error.model_copy(update={"logs": ()}))
            if isinstance(reply, (ExecuteReply, InspectReply, ReadbackReply, VerifyReply)):
                observed = reply.receipt.result if isinstance(reply, ExecuteReply) else reply.result
                if observed.failure:
                    verify_logs(observed.failure)
        return reply
