"""Revalidate one installed handler and authenticate on a private terminal."""

import fcntl
import hashlib
import importlib.util
import os
import signal
import stat
import sys
from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import Annotated

import anyio
import typer
from setup_system_sdk.adapters.failure_reporting import failure_report
from setup_system_sdk.adapters.posix.system_paths import protected
from setup_system_sdk.adapters.redaction import secret_values
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO, native_call
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs, Values
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.enums.operation import Outcome, ProviderMethod, WorkerMethod
from setup_system_sdk.contracts.failures import FailureReport, OperationError
from setup_system_sdk.contracts.manifests import Manifest
from setup_system_sdk.contracts.native_execution import (
    NativeFailureReply,
    NativeRequest,
    TrustedExecution,
)
from setup_system_sdk.contracts.operations import ActionEvent, Receipt, Result, Snapshot, StepPlan
from setup_system_sdk.contracts.providers import CapabilityRequest
from setup_system_sdk.contracts.transport import LIMIT
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import PluginDefinition

from setup_plugin_debian.adapters import apt
from setup_plugin_debian.adapters.authorization import authorize
from setup_plugin_debian.adapters.layout import (
    INSTALLED,
    require_installed_resource,
    verify_installation,
)
from setup_plugin_debian.models import PackageRequest
from setup_plugin_debian.platform_provider import PlatformProvider
from setup_plugin_debian.providers import PackageProvider, proposal

cli = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


def confirmed(io: WorkerThreadIO, raw: bytes) -> tuple[Snapshot, StepPlan]:
    _, snapshot, step, _ = validate_request(io, NativeRequest.model_validate_json(raw))
    return snapshot, step


def validate_request(
    io: WorkerThreadIO,
    req: NativeRequest,
) -> tuple[NativeRequest, Snapshot, StepPlan, TrustedExecution]:
    snap = req.snapshot
    if (
        req.method is not WorkerMethod.EXECUTE
        or snap is None
        or snap.operation_id != req.operation_id
    ):
        raise ValueError("Expected an approved operation")
    (step,) = [
        s for s in snap.plan.steps if s.step_key == req.step_key and s.executor == req.executor
    ]
    path = Path("/etc/setup-system/executors") / (step.executor.plugin_id + ".json")
    protected(path, directory=False)
    if not path.is_file():
        raise OperationError(
            FailureReport(
                code=ErrorCode.NATIVE_EXECUTOR_MISSING,
                plugin_id=step.executor.plugin_id,
                stage="native_authorization",
                message=f"Missing protected native executor {step.executor.plugin_id} "
                f"{step.executor.version} ({step.executor.release_digest}) at {path}.",
            )
        )
    record = TrustedExecution.model_validate_json(path.read_bytes())
    if (record.plugin_id, record.version, record.release_digest) != (
        step.executor.plugin_id,
        step.executor.version,
        step.executor.release_digest,
    ):
        raise OperationError(
            FailureReport(
                code=ErrorCode.NATIVE_EXECUTOR_VERSION_MISMATCH,
                plugin_id=step.executor.plugin_id,
                stage="native_authorization",
                message=f"Required {step.executor.plugin_id} {step.executor.version} "
                f"({step.executor.release_digest}), installed {record.plugin_id} "
                f"{record.version} ({record.release_digest}).",
            )
        )
    if step.handler not in record.allowed_handlers:
        raise ValueError(f"Handler {step.handler} has no protected execution grant")
    plugin = step.executor.plugin_id
    manifest = record.manifest_path
    if manifest not in record.resources or not manifest.is_relative_to(
        INSTALLED / "plugins" / plugin
    ):
        raise ValueError("The registered native manifest is outside its protected distribution")
    protected(manifest, directory=False)
    raw_manifest = manifest.read_bytes()
    if hashlib.sha256(raw_manifest).hexdigest() != record.resources[manifest]:
        raise ValueError("Installed native manifest digest differs from its executor record")
    metadata = Manifest.model_validate_json(raw_manifest)
    if (metadata.id, metadata.version, metadata.entry_point) != (
        plugin,
        record.version,
        record.definition,
    ):
        raise ValueError("Native definition differs from its installed executor manifest")
    if step.capability:
        from setup_plugin_debian.cleanup_provider import CleanupRequest

        schemas: dict[str, type[Inputs]] = {
            "system.packages": PackageRequest,
            "system.package-cleanup": CleanupRequest,
        }
        schema = schemas.get(step.capability)
        capability = next((cap for cap in metadata.provides if cap.id == step.capability), None)
        if (
            capability is None
            or schema is None
            or capability.version != step.contract_version
            or capability.request_schema != schema.model_json_schema()
        ):
            raise OperationError(
                FailureReport(
                    code=ErrorCode.NATIVE_EXECUTOR_VERSION_MISMATCH,
                    plugin_id=plugin,
                    stage="native_authorization",
                    message=(
                        f"Required {step.capability}/{step.contract_version} and its "
                        "declared input schema. Available contract: "
                        f"{capability.version if capability else 'absent'}."
                    ),
                )
            )
    else:
        action = next((action for action in metadata.actions if action.id == step.handler), None)
        if (
            action is None
            or action.contract_version != step.contract_version
            or not step.permissions <= set(action.permissions)
        ):
            raise ValueError("Native action differs from the installed plugin release")
        required = {r.id for r in action.requires}
        record.validate_providers(step, req.providers)
        if required != set(req.providers):
            raise ValueError("Native facts must match the installed action requirements")
        for binding in req.providers.values():
            provider = binding.executor
            if provider.plugin_id != "debian":
                raise ValueError("The installed native adapter requires its Debian fact provider")
            descriptor = INSTALLED / "plugin_catalog" / (provider.plugin_id + ".json")
            protected(descriptor, directory=False)
            if hashlib.sha256(descriptor.read_bytes()).hexdigest() != provider.release_digest:
                raise ValueError("Native provider release differs from its installed catalog")
    verify_installation(io, INSTALLED)
    for resource, expected in [
        (record.launcher, record.launcher_sha256),
        *record.resources.items(),
    ]:
        protected(resource, directory=False)
        with resource.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError("Installed executor resource changed")
    if not step.capability and (snap.executor != step.executor or snap.action_id != step.handler):
        raise ValueError("Unexpected local native executor")
    return req, snap, step, record


def perform(io: WorkerThreadIO, raw: bytes) -> None:
    request, snap, step, record = validate_request(io, NativeRequest.model_validate_json(raw))
    plan = step.proposal()
    if step.resources != tuple(plan.resources) or plan.outcome not in {
        Outcome.READY,
        Outcome.NO_CHANGES,
    }:
        raise ValueError("Native step exceeds its confirmation")
    if step.capability == "system.package-cleanup":
        from setup_plugin_debian.cleanup_provider import cleanup_request, run_cleanup

        if (
            step.executor.plugin_id != "debian"
            or step.handler != "package-cleanup"
            or snap.executor.plugin_id != "cleanup"
        ):
            raise ValueError("Unapproved cleanup executor")
        cleanup = cleanup_request(step.payload)
        if cleanup.release_digest != snap.executor.release_digest:
            raise ValueError("Cleanup request differs from the confirmed consumer release")
        run_cleanup(io, cleanup, plan)
    elif step.capability:
        if (
            step.executor.plugin_id != "debian"
            or step.handler != "packages"
            or step.capability != "system.packages"
        ):
            raise ValueError("Unrecognized installed provider handler")
        params = PackageRequest.model_validate(step.payload)
        if (
            params.consumer != snap.executor.plugin_id
            or params.release_digest != snap.executor.release_digest
            or params.evidence is not None
            or params.inventory
            or proposal(io, params, snap.holdings) != plan
        ):
            raise ValueError("Package preconditions changed")
        if plan.outcome == Outcome.READY:
            apt.apply_packages(io, params.consumer, params.release_digest, params.action, plan)
    else:
        plugin = step.executor.plugin_id
        binding = record.implementation
        if binding is None:
            raise ValueError("No native implementation registered for this local action")
        definition_module, definition_name = record.definition.split(":")
        package = definition_module.split(".")[0]
        module_name, function_name = binding.entry_point.split(":")
        if module_name.split(".")[0] != package or record.manifest_path.parent.name != package:
            raise ValueError("The native implementation must belong to its verified package")
        relative = (record.manifest_path.parent / "__init__.py").relative_to(INSTALLED).as_posix()
        source = INSTALLED / relative
        require_installed_resource(io, source, relative)
        spec = importlib.util.spec_from_file_location(
            package, source, submodule_search_locations=[str(source.parent)]
        )
        if not spec or not spec.loader:
            raise ValueError("Installed implementation unavailable")
        module = importlib.util.module_from_spec(spec)
        sys.modules[package] = module
        spec.loader.exec_module(module)
        factory = getattr(importlib.import_module(definition_module), definition_name)
        implementation = getattr(importlib.import_module(module_name), function_name)

        async def validate() -> tuple[PluginSettings, Inputs]:
            async def emit(event: ActionEvent) -> None:
                pass

            async def inspect(method: ProviderMethod, query: CapabilityRequest) -> Values:
                if (
                    method is not ProviderMethod.INSPECT
                    or query.capability not in request.providers
                ):
                    raise ValueError("Native revalidation requires an approved fact provider")
                if query.capability == "system.platform":
                    return await PlatformProvider().inspect(query, context)
                if query.capability == "system.packages" and query.payload.get("inventory"):
                    params = PackageRequest.model_validate(query.payload)
                    if params.consumer == plugin:
                        return await PackageProvider().inspect(query, context)
                raise ValueError("Unsupported native revalidation request")

            metadata = Manifest.model_validate_json(record.manifest_path.read_bytes())
            action = next(
                candidate for candidate in metadata.actions if candidate.id == step.handler
            )
            context = PluginContext(
                snap.operation_id,
                step.executor,
                anyio.Event(),
                emit,
                inspect,
                action=action,
                processes=replace(
                    io.processes,
                    session_fields=metadata.session_fields,
                    secrets=secret_values(snap.model_dump()),
                ),
                downloads=io.downloads,
                holdings=snap.holdings,
            )
            backend = factory(context)
            if not isinstance(backend, PluginDefinition):
                raise ValueError("Invalid installed native definition")
            command = backend.registry[step.handler]
            if command.metadata.contract_version != step.contract_version:
                raise ValueError("Installed native action contract differs from confirmation")
            settings = backend.settings_model.model_validate(snap.settings)
            inputs = command.validate(snap.inputs)
            # Step implementations validate the signed step and its plugin-specific envelope.
            if (
                binding.interface == "action"
                and await command.plan(settings, inputs, context) != plan
            ):
                raise ValueError("Confirmed native facts changed")
            return settings, inputs

        settings, inputs = anyio.from_thread.run(validate)
        if plan.outcome is Outcome.READY:
            if binding.interface == "step":
                implementation(io, snap, step)
            else:
                implementation(io, step.handler, settings, inputs, plan)


def launch(io: WorkerThreadIO, raw: bytes, response: bytes, stopped: Event) -> Receipt:
    snap, step = confirmed(io, raw)
    authorize(raw, response, stopped)
    return Receipt(
        operation_id=snap.operation_id,
        step_key=step.step_key,
        executor=step.executor,
        result=Result(
            outcome=Outcome.CHANGED,
            message="Native handler returned",
            resources=list(step.resources),
        ),
    )


def main() -> None:
    if os.geteuid() == 0:
        raise ValueError("Start the installed launcher as the application user")
    lock = Path("/run/setup-system")
    protected(lock, directory=True)
    descriptor = os.open(lock, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        cli()
    finally:
        os.close(descriptor)


def write_child_failure(request_path: Path, report: FailureReport) -> None:
    """Return the inner executor's sanitized failure through its private request directory."""
    directory = request_path.parent
    info = directory.lstat()
    if (
        request_path.name != "request"
        or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("Native failure report requires a private request directory")
    payload = NativeFailureReply(kind="failure", version="1", report=report).model_dump_json()
    raw = payload.encode()
    if len(raw) > LIMIT:
        raise ValueError("Native failure report exceeds the machine message limit")
    descriptor = os.open(
        directory / "failure", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
    )
    with os.fdopen(descriptor, "wb") as stream:
        if stream.write(raw) != len(raw):
            raise OSError("Incomplete native failure report")
        stream.flush()


@cli.callback(invoke_without_command=True)
def dispatch(
    authorization_fd: Annotated[int | None, typer.Option("--authorization-fd")] = None,
    perform_request: Annotated[tuple[Path, str] | None, typer.Option("--perform")] = None,
) -> None:
    stopped = Event()
    report_secrets: list[str] = []
    previous = signal.signal(signal.SIGUSR1, lambda *_: stopped.set())
    try:
        try:
            anyio.run(
                native_call,
                lambda io: _dispatch(
                    io, authorization_fd, perform_request, stopped, report_secrets
                ),
            )
        except Exception as exc:
            if authorization_fd is not None:
                try:
                    print(
                        NativeFailureReply(
                            kind="failure",
                            version="1",
                            report=failure_report(
                                exc,
                                stage="native_execution",
                                secrets=tuple(report_secrets),
                            ),
                        ).model_dump_json(),
                        flush=True,
                    )
                except OSError:
                    # Preserve the primary exception if the machine channel closed.
                    pass
            elif perform_request is not None:
                try:
                    report = failure_report(
                        exc,
                        stage="native_execution",
                        secrets=tuple(report_secrets),
                    )
                    write_child_failure(
                        perform_request[0],
                        report,
                    )
                except (OSError, ValueError):
                    # The terminal remains the fallback if the private reply is unavailable.
                    pass
                else:
                    try:
                        typer.echo(f"Error [{report.code.value}] {report.message}", err=True)
                    except OSError:
                        pass
                    raise SystemExit(1) from exc
            raise
    finally:
        signal.signal(signal.SIGUSR1, previous)


def _dispatch(
    io: WorkerThreadIO,
    authorization_fd: int | None,
    perform_request: tuple[Path, str] | None,
    stopped: Event,
    report_secrets: list[str],
) -> None:
    """Accept exactly one approved native execution request."""
    if (authorization_fd is None) == (perform_request is None):
        raise typer.BadParameter("Select exactly one native request")
    if authorization_fd is not None:
        with os.fdopen(authorization_fd, "rb", buffering=0) as secret:
            response = secret.read(1025)
        report_secrets.append(response.decode("utf-8", "replace"))
        raw = sys.stdin.buffer.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Oversized native request")
        try:
            approved = NativeRequest.model_validate_json(raw)
        except ValueError:
            pass
        else:
            report_secrets.extend(secret_values(approved.model_dump()))
        print(launch(io, raw, response, stopped).model_dump_json())
        return
    assert perform_request is not None
    path, digest = perform_request
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Invalid request file")
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Native request changed")
    try:
        approved = NativeRequest.model_validate_json(raw)
    except ValueError:
        pass
    else:
        report_secrets.extend(secret_values(approved.model_dump()))
    perform(io, raw)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        from setup_system_sdk.adapters.failure_reporting import describe_failure, failure_report

        typer.echo(describe_failure(failure_report(exc, stage="native_execution")), err=True)
        raise SystemExit(1) from exc
