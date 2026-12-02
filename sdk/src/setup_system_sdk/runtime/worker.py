"""Execute one bounded, versioned command in the activated extension interpreter."""

import argparse
import os
from dataclasses import replace
from importlib import metadata
from uuid import UUID, uuid4

import anyio

from setup_system_sdk import PLUGIN_GROUP, ActionEvent, StepPlan
from setup_system_sdk.adapters.downloads import download_session
from setup_system_sdk.adapters.failure_reporting import describe_failure, failure_report, sanitized
from setup_system_sdk.adapters.processes import (
    ExecutionProcesses,
    ProcessRunner,
)
from setup_system_sdk.adapters.redaction import clean, secret_values
from setup_system_sdk.contracts.common import Values
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.enums.operation import (
    CancellationPolicy,
    EventPhase,
    Outcome,
    ProviderMethod,
    WorkerMethod,
    WorkerMode,
)
from setup_system_sdk.contracts.failures import FailureReport, OutputLog
from setup_system_sdk.contracts.manifests import Manifest
from setup_system_sdk.contracts.operations import Receipt, Result
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.contracts.transport import (
    LIMIT,
    ExecuteReply,
    ExecuteRequest,
    FailureReply,
    InspectReply,
    ReadbackReply,
    Reply,
    Request,
    UpgradeSettingsRequest,
    VerifyReply,
    requested_action,
    requested_holdings,
)
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.methods import ContractError, WorkerSession
from setup_system_sdk.runtime.protocol import (
    HEARTBEAT_CODE,
    HEARTBEAT_INTERVAL_SECONDS,
    MESSAGES,
    CancelMessage,
    EventMessage,
    Exchange,
    Message,
    ProviderCallMessage,
    ProviderPayload,
    ProviderReplyMessage,
    ReplyMessage,
    RequestMessage,
)
from setup_system_sdk.runtime.registry import PluginDefinition


def installed_entry(plugin_id: str) -> tuple[metadata.EntryPoint, Manifest]:
    entries = tuple(metadata.entry_points(group=PLUGIN_GROUP, name=plugin_id))
    if len(entries) != 1 or entries[0].dist is None:
        raise ContractError(
            ErrorCode.INCOMPATIBLE_PLUGIN, "Activate the reviewed extension release."
        )
    entry = entries[0]
    package = entry.module.split(".")[0]
    assert entry.dist is not None
    source = entry.dist.locate_file(f"{package}/manifest.json")
    manifest = Manifest.model_validate_json(source.read_text())
    if (
        manifest.id != plugin_id
        or manifest.entry_point != entry.value
        or manifest.version != entry.dist.version
    ):
        raise ContractError(
            ErrorCode.INCOMPATIBLE_PLUGIN, "Extension metadata and entry point differ."
        )
    return entry, manifest


def compose(
    entry: metadata.EntryPoint, manifest: Manifest, context: PluginContext | None
) -> PluginDefinition:
    implementation = entry.load()(context)
    if not isinstance(implementation, PluginDefinition):
        raise ContractError(
            ErrorCode.INCOMPATIBLE_PLUGIN, "The entry point has no plugin definition"
        )
    expected = implementation.contract()
    if expected != manifest.model_dump(mode="json", include=set(expected)):
        raise ContractError(
            ErrorCode.INCOMPATIBLE_PLUGIN,
            "Installed action or capability definitions differ from the release manifest",
        )
    return implementation


def load_backend(plugin_id: str) -> tuple[PluginDefinition, Manifest]:
    entry, manifest = installed_entry(plugin_id)
    return compose(entry, manifest, None), manifest


async def dispatch(request: Request, mode: WorkerMode, context: PluginContext) -> Reply:
    if (mode is WorkerMode.EXECUTE) != isinstance(request, ExecuteRequest) or (
        (mode is WorkerMode.UPGRADE) != isinstance(request, UpgradeSettingsRequest)
    ):
        raise ContractError(ErrorCode.INVALID_REQUEST, "Invalid dispatch mode")
    entry, manifest = installed_entry(request.plugin_id)
    if context.processes is None:
        raise ValueError("Missing process budget for the worker request")
    processes = replace(context.processes, session_fields=manifest.session_fields)
    context = replace(context, processes=processes)
    if request.executor != context.executor or (manifest.id, manifest.version) != (
        context.executor.plugin_id,
        context.executor.version,
    ):
        raise ContractError(ErrorCode.INCOMPATIBLE_PLUGIN, "Executor identity changed")
    if isinstance(request, ExecuteRequest):
        native_terminal = (
            request.action_id == request.snapshot.action_id
            and request.snapshot.grants_terminal(
                context.executor, request.confirmed_step(), manifest
            )
        )
        context = replace(
            context,
            provider_call=None,
            processes=replace(processes, native_terminal=native_terminal),
        )
    definition = compose(entry, manifest, context)
    if isinstance(request, UpgradeSettingsRequest):
        from setup_system_sdk.configuration.upgrade import convert_profile

        return convert_profile(request, definition.settings_model)
    return await WorkerSession(definition, manifest, context).invoke(request)


def diagnostic_reply(reply: Reply, request: Request, exchange_id: UUID) -> Reply:
    """Keep process output out of protocol frames and sanitize newly issued receipts."""
    sensitive = secret_values(request.model_dump())

    def report(detail: FailureReport) -> FailureReport:
        detail = sanitized(detail, sensitive)

        def without_logs(item: FailureReport) -> FailureReport:
            return item.model_copy(
                update={"logs": (), "related": tuple(without_logs(r) for r in item.related)}
            )

        detail = without_logs(detail)
        if len(detail.model_dump_json().encode()) > LIMIT // 2:
            import sys

            def print_report(item: FailureReport) -> None:
                print(describe_failure(item), file=sys.stderr, flush=True)
                for related in item.related:
                    print_report(related)

            print_report(detail)
            detail = FailureReport(
                code=detail.code,
                message=detail.message.split("\n", 1)[0][:512] or detail.code.value,
                stage=detail.stage,
                diagnostic_id=detail.diagnostic_id,
                operation_id=request.operation_id,
                plugin_id=request.plugin_id,
                action_id=requested_action(request),
                generation=request.executor.generation if request.executor else None,
                release_digest=request.executor.release_digest if request.executor else None,
                outcome=detail.outcome,
                cancelled=detail.cancelled,
            )
        return detail.model_copy(
            update={"logs": (OutputLog(identifier=exchange_id, channels=("stdout", "stderr")),)}
        )

    def observed(result: Result) -> Result:
        message = clean(result.message, sensitive)
        cause = result.failure
        if cause is None and result.outcome in {
            Outcome.FAILED,
            Outcome.PARTIAL,
            Outcome.UNKNOWN_OUTCOME,
            Outcome.NOT_APPLIED,
        }:
            cause = FailureReport(
                code=ErrorCode.UNKNOWN_OUTCOME
                if result.outcome is Outcome.UNKNOWN_OUTCOME
                else ErrorCode.WORKER_FAILED,
                stage=request.method.value,
                message=message or result.outcome.value,
                outcome=result.outcome,
                diagnostic_id=exchange_id,
                operation_id=request.operation_id,
                plugin_id=request.plugin_id,
                action_id=requested_action(request),
                generation=request.executor.generation if request.executor else None,
                release_digest=request.executor.release_digest if request.executor else None,
            )
        return result.model_copy(
            update={"message": message, "failure": report(cause) if cause else None}
        )

    if isinstance(reply, FailureReply):
        return FailureReply(error=report(reply.error))
    if isinstance(reply, ExecuteReply):
        return ExecuteReply(
            receipt=reply.receipt.model_copy(update={"result": observed(reply.receipt.result)})
        )
    if isinstance(reply, (InspectReply, ReadbackReply, VerifyReply)):
        return reply.model_copy(update={"result": observed(reply.result)})
    return reply


async def serve(mode: WorkerMode, output: int, native_fd: int | None = None) -> None:
    """Serve one bounded exchange over the dedicated protocol descriptor."""
    mode = WorkerMode(mode)
    pending = bytearray()

    async def line() -> bytes:
        while True:
            pos = pending.find(b"\n")
            if pos >= 0:
                raw = bytes(pending[: pos + 1])
                del pending[: pos + 1]
                return raw
            if len(pending) >= LIMIT:
                raise ValueError("Oversized worker request")
            await anyio.wait_readable(0)
            block = os.read(0, min(16384, LIMIT - len(pending)))
            if not block:
                raise EOFError
            pending.extend(block)

    raw = await line()
    first = MESSAGES.validate_json(raw)
    if not isinstance(first, RequestMessage):
        raise ValueError("Missing request")
    exchange = Exchange(first.request_id)
    exchange.decode(raw)
    request = first.payload
    cancelled = anyio.Event()
    lock = anyio.Lock()
    write_lock = anyio.Lock()

    async def send(message: Message) -> None:
        async with write_lock:
            frame = memoryview(exchange.encode(message))
            while frame:
                await anyio.wait_writable(output)
                frame = frame[os.write(output, frame) :]

    async def emit(event: ActionEvent) -> None:
        await send(EventMessage(request_id=first.request_id, payload=event))

    async def native() -> Receipt:
        if native_fd is None or mode is not WorkerMode.EXECUTE:
            raise ValueError("Missing native execution grant")
        await emit(ActionEvent(phase=EventPhase.PREPARED, message_code="authorize"))
        data = bytearray()
        while len(data) <= LIMIT:
            await anyio.wait_readable(native_fd)
            block = os.read(native_fd, min(LIMIT + 1 - len(data), 16384))
            if not block:
                return Receipt.model_validate_json(data)
            data.extend(block)
        raise ValueError("Native receipt exceeds its bound")

    outgoing, incoming = anyio.create_memory_object_stream[ProviderReplyMessage](1)

    step = request.confirmed_step() if isinstance(request, ExecuteRequest) else None
    mutating = mode is WorkerMode.EXECUTE and request.method is WorkerMethod.EXECUTE
    policy = step.cancellation if mutating and step else CancellationPolicy.TERMINATE
    scope = anyio.CancelScope()
    processes = ExecutionProcesses(
        ProcessRunner(),
        query_timeout=float(os.environ.pop("SETUP_SYSTEM_WORKER_QUERY_TIMEOUT", "180")),
        terminal_timeout=float(os.environ.pop("SETUP_SYSTEM_WORKER_TERMINAL_TIMEOUT", "900")),
        grace=float(os.environ.pop("SETUP_SYSTEM_WORKER_GRACE", "5")),
        cancelled=cancelled,
        mutating=mutating,
        cancellation=policy,
        secrets=secret_values(request.model_dump()),
    )

    def stop() -> None:
        cancelled.set()
        if policy is CancellationPolicy.TERMINATE:
            scope.cancel()

    async def receive() -> None:
        try:
            while True:
                message = exchange.decode(await line())
                if isinstance(message, CancelMessage):
                    stop()
                elif isinstance(message, ProviderReplyMessage):
                    await outgoing.send(message)
                else:
                    raise ValueError("Unexpected worker message")
        except EOFError:
            stop()

    async def call(method: ProviderMethod, cap: CapabilityRequest) -> Values | StepPlan:
        async with lock:
            identifier = uuid4()
            await send(
                ProviderCallMessage(
                    request_id=first.request_id,
                    call_id=identifier,
                    payload=ProviderPayload(method=method, request=cap),
                )
            )
            response = await incoming.receive()
            if response.call_id != identifier:
                raise ValueError("Invalid provider reply")
            if method is ProviderMethod.PLAN:
                return StepPlan.model_validate(response.payload)
            if isinstance(response.payload, StepPlan):
                raise ValueError("Expected provider facts")
            return response.payload

    async def heartbeat() -> None:
        while True:
            await anyio.sleep(HEARTBEAT_INTERVAL_SECONDS)
            await emit(ActionEvent(phase=EventPhase.PREPARED, message_code=HEARTBEAT_CODE))

    async with (
        download_session() as downloads,
        incoming,
        outgoing,
        anyio.create_task_group() as tasks,
    ):
        tasks.start_soon(receive)
        async with anyio.create_task_group() as liveness:
            if mode is not WorkerMode.EXECUTE:
                liveness.start_soon(heartbeat)
            try:
                if request.executor is None or request.operation_id is None:
                    raise ContractError(ErrorCode.INVALID_REQUEST, "Operation identity required")
                context = PluginContext(
                    request.operation_id,
                    request.executor,
                    cancelled,
                    emit,
                    call,
                    holdings=requested_holdings(request),
                    native_call=native if native_fd is not None else None,
                    processes=processes,
                    downloads=downloads,
                )
                with scope:
                    reply = await dispatch(request, mode, context)
                if scope.cancel_called:
                    raise ContractError(
                        ErrorCode.UNKNOWN_OUTCOME,
                        "Execution stopped. Inspect the operation before retrying.",
                    )
            except Exception as exc:
                report = failure_report(
                    exc,
                    stage=request.method.value,
                    component=request.plugin_id,
                    action_id=requested_action(request),
                    operation_id=request.operation_id,
                    generation=request.executor.generation if request.executor else None,
                    release_digest=request.executor.release_digest if request.executor else None,
                    secrets=secret_values(request.model_dump()),
                    default_code=exc.code
                    if isinstance(exc, ContractError)
                    else ErrorCode.WORKER_FAILED,
                )
                if cancelled.is_set():
                    report = report.model_copy(update={"cancelled": True})
                if isinstance(exc, ContractError):
                    report = report.model_copy(update={"field": exc.field})
                reply = FailureReply(error=report)
            finally:
                liveness.cancel_scope.cancel()
        reply = diagnostic_reply(reply, request, first.request_id)
        await send(ReplyMessage(request_id=first.request_id, payload=reply))
        tasks.cancel_scope.cancel()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=tuple(WorkerMode))
    parser.add_argument("protocol_fd", type=int)
    parser.add_argument("native_fd", nargs="?")
    arguments = parser.parse_args()
    if os.geteuid() == 0:
        return 2
    native_fd = (
        int(arguments.native_fd)
        if arguments.native_fd is not None and arguments.mode == WorkerMode.EXECUTE
        else None
    )
    output = arguments.protocol_fd
    os.set_inheritable(output, False)
    os.set_blocking(output, False)
    try:
        anyio.run(serve, WorkerMode(arguments.mode), output, native_fd, backend="asyncio")
    finally:
        os.close(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
