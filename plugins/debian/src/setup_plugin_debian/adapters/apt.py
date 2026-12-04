"""Resolve and verify immutable Debian package transactions for a trusted plugin."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Annotated, Literal, Self

import anyio
import typer
from pydantic import Field, model_validator
from setup_system_debian_platform.packages import PackageAction, PackageResource, ServiceAction
from setup_system_sdk.adapters.downloads import GITHUB_RELEASE_HOSTS
from setup_system_sdk.adapters.github_releases import GithubRelease
from setup_system_sdk.adapters.posix.system_paths import protected
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO, native_call
from setup_system_sdk.contracts.common import Identifier, Inputs
from setup_system_sdk.contracts.constraints import Digest
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import CancellationPolicy, Outcome
from setup_system_sdk.contracts.enums.resources import ResourceEffect, ResourceOwnership
from setup_system_sdk.contracts.failures import FailureReport, OperationError
from setup_system_sdk.contracts.operations import Plan, Result
from setup_system_sdk.contracts.resources import Resource
from setup_system_sdk.ports.download import DownloadPolicy

from setup_plugin_debian.adapters.layout import (
    INSTALLED,
    NATIVE_PYTHON,
    require_installed_resource,
    resource_root,
)
from setup_plugin_debian.adapters.native import run_native_play
from setup_plugin_debian.adapters.platform import architecture, current_target
from setup_plugin_debian.adapters.service_policy import defer_services

PackageName = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9+.-]+$", max_length=128)]
SOURCE = "config/base/debian.sources"
DPKG_INVENTORY_LIMIT = 8 * 1024 * 1024
APT_METADATA_BATCH = 32


class DebianRelease(Inputs):
    github: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*/[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
    asset: dict[str, str]


class IdleRequirement(Inputs):
    service: str = Field(pattern=r"^[a-zA-Z0-9_-]+\.service$")
    processes: tuple[Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]+$")], ...] = Field(max_length=8)


class Packages(Inputs):
    names: tuple[PackageName, ...] = Field(max_length=64)
    retired_names: tuple[PackageName, ...] = Field(default=(), max_length=64)
    backports: tuple[PackageName, ...] = ()
    vendor_source: bool = False
    release: DebianRelease | None = None
    requires_idle: IdleRequirement | None = None
    removal_guard: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,47}\.py$")
    service: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]+\.service$")

    @model_validator(mode="after")
    def distinct_sources(self) -> Self:
        if not self.names and (not self.retired_names or self.release or self.service):
            raise ValueError("A removal-only package catalog requires retired package names")
        if (
            len(self.names) != len(set(self.names))
            or len(self.retired_names) != len(set(self.retired_names))
            or set(self.names).intersection(self.retired_names)
            or len(self.backports) != len(set(self.backports))
            or set(self.backports) - set(self.names)
            or (self.release and self.backports)
        ):
            raise ValueError("Package names and optional backports must be unique and reviewed")
        return self

    def accepts_removal(self, name: str) -> bool:
        return name in self.names or name in self.retired_names

    def check_retired_selection(self, rows: list[Resource]) -> None:
        if (
            len(rows) != 1
            or rows[0].identity not in self.retired_names
            or rows[0].effect != ResourceEffect.REMOVE
        ):
            raise ValueError("Select exactly one reviewed retired package")

    def candidates(self) -> list[str]:
        return [
            name + "/trixie-backports" if name in self.backports else name for name in self.names
        ]


SERVICE_TRANSITIONS = {
    ServiceAction.START: ("start", "active"),
    ServiceAction.STOP: ("stop", "inactive"),
}


REMOVALS = frozenset({LifecycleAction.UNINSTALL, PackageAction.REMOVE_RETIRED})


class RetiredPackage(Inputs):
    name: PackageName = Field(
        title="Formerly managed package",
        description="Choose one package removed from this plugin's install list.",
        json_schema_extra={"ui": {"choice_provider": "retired-packages"}},
    )


class Approval(Inputs):
    release_digest: Digest
    plugin_id: Identifier
    action_id: (
        Literal[LifecycleAction.INSTALL, LifecycleAction.UPDATE, LifecycleAction.UNINSTALL]
        | PackageAction
        | ServiceAction
    )
    plan: Plan


class Authorization(Inputs):
    approval: Approval


def apt_environment(root: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "LC_ALL": "C",
        "HOME": "/",
        "APT_CONFIG": str(root / "config/base/apt.conf"),
        "DEBIAN_FRONTEND": "noninteractive",
        "SYSTEMD_OFFLINE": "1",
    }


def query(
    io: WorkerThreadIO, argv: list[str], root: Path, timeout: int = 30, *, stage: Path | None = None
) -> str:
    result = io.command(
        argv,
        env=apt_environment(root) | ({"TMPDIR": str(stage)} if stage else {}),
        cwd="/",
        stdin=subprocess.DEVNULL,
        check=False,
        max_output_bytes=2_000_000,
        timeout=timeout,
    )
    result.check_returncode()
    return result.stdout


def installed(io: WorkerThreadIO, package: str) -> str | None:
    result = io.command(
        [
            "/usr/bin/dpkg-query",
            "-W",
            "-f=${binary:Package}|${Architecture}|${Status}|${Version}\\n",
            "--",
            package,
        ],
        stdin=subprocess.DEVNULL,
        check=False,
        max_output_bytes=4096,
        timeout=5,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
    )
    if (
        result.returncode == 1
        and not result.stdout
        and result.stderr.strip().lower() == "dpkg-query: no packages found matching " + package
    ):
        return None
    if result.returncode or not result.stdout:
        raise ValueError(f"Cannot read Debian package state for {package}")
    return _installed_state(package, result.stdout.splitlines())


def _installed_state(package: str, lines: Iterable[str]) -> str | None:
    native_arch = architecture(os.uname().machine)
    selected: list[tuple[str, str, str]] = []
    for line in lines:
        fields = line.split("|", 3)
        if len(fields) != 4:
            raise ValueError(f"Cannot parse Debian package state for {package}")
        identity, arch, status, version = fields
        if identity not in {package, f"{package}:{arch}"}:
            raise ValueError(f"Unexpected Debian package identity for {package}: {identity!r}")
        if arch in {native_arch, "all", ""}:
            selected.append((arch, status, version))
    if len(selected) > 1:
        raise ValueError(f"Ambiguous Debian package state for {package}")
    if not selected:
        return None
    arch, status, version = selected[0]
    if status.endswith((" ok not-installed", " ok config-files")):
        return None
    if status in {"hold ok installed", "install ok installed"}:
        if arch not in {native_arch, "all"} or not re.fullmatch(r"[0-9A-Za-z.+:~-]+", version):
            raise ValueError(f"Invalid installed Debian package version for {package}: {version!r}")
        return version
    raise ValueError(f"Repair the partial dpkg state for {package} before installing packages")


def installed_versions(io: WorkerThreadIO, packages: Iterable[str]) -> dict[str, str | None]:
    """Read one bounded dpkg snapshot for a reviewed package set."""
    names = set(packages)
    if not names:
        return {}
    result = io.command(
        [
            "/usr/bin/dpkg-query",
            "-W",
            "-f=${binary:Package}|${Architecture}|${Status}|${Version}\\n",
        ],
        stdin=subprocess.DEVNULL,
        check=False,
        max_output_bytes=DPKG_INVENTORY_LIMIT,
        timeout=30,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
    )
    result.check_returncode()
    if not result.stdout:
        raise ValueError("Cannot read the Debian package database")
    selected: dict[str, list[str]] = {name: [] for name in names}
    for line in result.stdout.splitlines():
        identity = line.partition("|")[0].partition(":")[0]
        if identity in selected:
            selected[identity].append(line)
    return {name: _installed_state(name, selected[name]) for name in names}


def package_digests(
    io: WorkerThreadIO, root: Path, opts: list[str], versions: Mapping[str, str]
) -> dict[str, str]:
    """Resolve exact signed-index digests with bounded APT metadata batches."""
    digests: dict[str, set[str]] = {name: set() for name in versions}
    native_arch = architecture(os.uname().machine)
    names = sorted(versions)
    for offset in range(0, len(names), APT_METADATA_BATCH):
        batch = names[offset : offset + APT_METADATA_BATCH]
        metadata = query(
            io,
            [
                "/usr/bin/apt-cache",
                *opts,
                "show",
                "--",
                *(f"{name}={versions[name]}" for name in batch),
            ],
            root,
        )
        for paragraph in re.split(r"(?:\r?\n){2,}", metadata.strip()):
            fields: dict[str, str] = {}
            for line in paragraph.splitlines():
                if line.startswith((" ", "\t")):
                    continue
                key, separator, value = line.partition(":")
                if not separator:
                    raise ValueError("Invalid APT package metadata")
                if key in {"Package", "Version", "Architecture", "SHA256"}:
                    if key in fields:
                        raise ValueError("Duplicate APT package metadata field")
                    fields[key] = value.strip()
            name = fields.get("Package")
            if (
                name not in batch
                or fields.get("Version") != versions[name]
                or fields.get("Architecture") not in {native_arch, "all"}
                or not re.fullmatch(r"[0-9a-f]{64}", fields.get("SHA256", ""))
            ):
                raise ValueError("APT package metadata differs from the reviewed closure")
            digests[name].add(fields["SHA256"])
    if any(len(values) != 1 for values in digests.values()):
        raise ValueError("Missing or ambiguous package digest")
    return {name: next(iter(values)) for name, values in digests.items()}


def options(root: Path, stage: Path, folder: Path, packages: Packages) -> list[str]:
    return [
        "-o",
        f"Dir::Etc::sourcelist={root / SOURCE}",
        "-o",
        "Dir::Etc::sourceparts=" + (str(folder / "sources") if packages.vendor_source else "-"),
        "-o",
        "Dir::Etc::preferences="
        + (str(folder / "preferences") if packages.vendor_source else "/dev/null"),
        "-o",
        f"Dir::State::lists={stage / 'lists'}",
        "-o",
        f"Dir::Cache::archives={stage / 'archives'}",
        "-o",
        "Dpkg::Options::=--force-confold",
    ]


def closure(output: str) -> dict[str, tuple[str | None, str]]:
    if "The following packages will be DOWNGRADED:" in output:
        raise ValueError("A downgrade requires a separate reviewed transaction")
    installs = {}
    configured = {}
    for row in output.splitlines():
        if row.startswith(("Remv ", "Purg ", "Del ")):
            raise ValueError("Install would remove packages")
        if row.startswith(("Inst ", "Conf ")):
            match = re.fullmatch(
                r"(Inst|Conf) ([a-z0-9][a-z0-9+.-]+)(?: \[([^]\s]+)\])? "
                r"\(([^ )]+)(?: [^)]*)?\)(?: \[\])?",
                row,
            )
            if not match:
                raise ValueError("Unsupported or foreign APT action")
            verb, package, old, version = match.groups()
            if verb == "Inst":
                if package in installs:
                    raise ValueError("Duplicate package in simulation")
                installs[package] = (old, version)
            else:
                if package in configured:
                    raise ValueError("Duplicate configure step")
                configured[package] = version
    if configured != {package: new for package, (_, new) in installs.items()}:
        raise ValueError("Unmatched package actions require dpkg recovery")
    return installs


def archive(io: WorkerThreadIO, stage: Path, packages: Packages) -> tuple[Path, str] | None:
    release = packages.release
    if release is None:
        return None
    if not release.github or len(packages.names) != 1:
        raise ValueError("An official release requires one package identity")
    arch, supported = current_target(io)
    if not supported:
        raise ValueError("Unsupported Debian target")
    metadata = io.download(
        f"https://api.github.com/repos/{release.github}/releases/latest",
        DownloadPolicy(frozenset({"api.github.com"}), 1024 * 1024, 20, follow_redirects=False),
    )
    latest = GithubRelease.model_validate_json(metadata)
    tag = re.fullmatch(r"v?([0-9]+(?:\.[0-9]+){1,5})", latest.tag_name)
    if (
        latest.draft
        or latest.prerelease
        or not latest.published_at
        or not tag
        or arch not in release.asset
    ):
        raise ValueError("No stable official release for this architecture")
    version = tag[1]
    filename = release.asset[arch].replace("{version}", version)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]{1,180}\.deb", filename):
        raise ValueError("Invalid official Debian package name")
    url, expected = latest.asset(release.github, filename)
    content = io.download(url, DownloadPolicy(GITHUB_RELEASE_HOSTS, 350 * 1024 * 1024, 30))
    checksum = hashlib.sha256(content).hexdigest()
    if checksum != expected:
        raise ValueError("Release archive digest differs")
    path = stage / filename
    path.write_bytes(content)
    path.chmod(0o644)
    identity = query(
        io,
        [
            "/usr/bin/dpkg-deb",
            "--show",
            "--showformat=${Package}|${Architecture}|${Version}",
            str(path),
        ],
        resource_root(),
        stage=stage,
    )
    name, deb_arch, deb_version = identity.split("|")
    if name != packages.names[0] or deb_arch != arch or deb_version.partition("-")[0] != version:
        raise ValueError("Upstream archive identity differs")
    return path, checksum


UNIT_ROOTS = (
    Path("/etc/systemd/system"),
    Path("/run/systemd/system"),
    Path("/usr/lib/systemd/system"),
)


def unit_info(io: WorkerThreadIO, service: str) -> dict[str, str]:
    paths = {root / service for root in UNIT_ROOTS}
    for path in paths:
        if path.is_symlink():
            raise ValueError("A system unit link or administrator mask requires review")
        protected(path, directory=False)
    state = io.command(
        [
            "/usr/bin/systemctl",
            "--system",
            "--no-ask-password",
            "show",
            service,
            "--property=LoadState,ActiveState,FragmentPath",
        ],
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
        check=False,
        timeout=10,
    )
    if state.returncode not in {0, 4}:
        state.check_returncode()
    facts = dict(line.split("=", 1) for line in state.stdout.splitlines() if "=" in line)
    if facts.get("LoadState") not in {"loaded", "not-found"} or facts.get("ActiveState") not in {
        "inactive",
        "active",
    }:
        raise ValueError("Cannot verify the system manager service state")
    fragment = facts.get("FragmentPath", "")
    if (fragment and Path(fragment) not in paths) or (
        facts["LoadState"] == "loaded" and not fragment
    ):
        raise ValueError("Unexpected system service fragment")
    return facts


def require_idle(io: WorkerThreadIO, packages: Packages) -> None:
    rule = packages.requires_idle
    if rule is None:
        return
    if unit_info(io, rule.service)["ActiveState"] != "inactive":
        raise ValueError("Disconnect the client and stop its active service before updating")
    for process in rule.processes:
        if (
            io.command(
                ["/usr/bin/pgrep", "-x", process], check=False, timeout=10, stream_output=True
            ).returncode
            != 1
        ):
            raise ValueError("Close the active application before updating")


def keyring(path: Path) -> None:
    try:
        protected(path, directory=False)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError("Missing or empty keyring")
    except (OSError, ValueError) as exc:
        raise ValueError("The Debian archive keyring must be a protected regular file") from exc


def resolve(io: WorkerThreadIO, root: Path, stage: Path, folder: Path, packages: Packages) -> Plan:
    if not packages.names:
        return Plan(outcome=Outcome.BLOCKED, summary="This catalog permits only package removal")
    keyring(Path("/usr/share/keyrings/debian-archive-keyring.pgp"))
    opts = options(root, stage, folder, packages)
    for name in ("lists", "archives"):
        (stage / name).mkdir(mode=0o755)
    query(io, ["/usr/bin/apt-get", *opts, "update", "--error-on=any"], root, 180)
    external = archive(io, stage, packages)
    targets = [str(external[0])] if external else packages.candidates()
    args = ["--no-remove", "--no-install-recommends", "install", "--", *targets]
    rows = closure(query(io, ["/usr/bin/apt-get", *opts, "--simulate", *args], root))
    if any(name in rows and rows[name][0] is not None for name in packages.names):
        require_idle(io, packages)
    names = sorted(set(rows) | set(packages.names))
    before_versions = installed_versions(io, names)
    for name, (old, _) in rows.items():
        if old != before_versions[name]:
            raise ValueError(f"Package {name} changed during resolution")
    digests = package_digests(
        io,
        root,
        opts,
        {name: new for name, (_, new) in rows.items() if not (external and name in packages.names)},
    )
    resources = []
    for name in names:
        before = before_versions[name]
        if name not in rows:
            if before is None:
                raise ValueError("Package was absent from the resolved transaction")
            resources.append(
                Resource(
                    kind=PackageResource.PACKAGE,
                    identity=name,
                    ownership=ResourceOwnership.PREEXISTING
                    if name in packages.names
                    else ResourceOwnership.SHARED,
                    before=before,
                    after=before,
                )
            )
            continue
        old, new = rows[name]
        resources.append(
            Resource(
                kind=PackageResource.PACKAGE,
                identity=name,
                ownership=ResourceOwnership.CREATED if old is None else ResourceOwnership.MODIFIED,
                before=before,
                after=new,
                source_sha256=external[1] if external and name in packages.names else digests[name],
                cleanup=old is None and name in packages.names,
            )
        )
    return Plan(
        summary="Install the reviewed signed Debian package closure",
        resources=resources,
        warnings=[
            "Installed packages and maintainer-script changes have limited rollback.",
            "Keep shared dependencies for other programs. Review APT autoremove separately.",
        ],
        outcome=Outcome.READY if rows else Outcome.NO_CHANGES,
    )


def package_plan(io: WorkerThreadIO, folder: Path) -> Plan:
    if not current_target(io)[1]:
        return Plan(
            outcome=Outcome.BLOCKED, summary="Requires supported Debian 13 and native architecture"
        )
    with tempfile.TemporaryDirectory(prefix="setup-system-apt-plan-") as directory:
        return resolve(
            io,
            resource_root(),
            Path(directory),
            folder,
            Packages.model_validate_json((folder / "apt.json").read_bytes()),
        )


def removal(io: WorkerThreadIO, root: Path, packages: Packages, selected: list[Resource]) -> Plan:
    if not current_target(io)[1]:
        return Plan(outcome=Outcome.BLOCKED, summary="Package removal requires supported Debian")
    rows = []
    for row in selected:
        if (
            row.kind != PackageResource.PACKAGE
            or not row.cleanup
            or row.ownership != ResourceOwnership.CREATED
            or not packages.accepts_removal(row.identity)
            or row.before is None
            or row.effect != ResourceEffect.REMOVE
        ):
            raise ValueError("Package removal lacks a reviewed native ownership record")
        version = installed(io, row.identity)
        if version is None:
            continue
        if version != row.before:
            raise ValueError("Package changed after installation")
        status = query(
            io,
            [
                "/usr/bin/dpkg-query",
                "-W",
                "-f=${db:Status-Want}|${Essential}|${Protected}|${Architecture}",
                "--",
                row.identity,
            ],
            root,
        ).split("|")
        if (
            len(status) != 4
            or status[0] != "install"
            or "yes" in status[1:3]
            or status[3] not in {current_target(io)[0], "all"}
        ):
            raise ValueError("Refusing a held, protected, essential or foreign package")
        rows.append(row)
    if not rows:
        return Plan(outcome=Outcome.NO_CHANGES, summary="Owned application packages are absent")
    names = {r.identity for r in rows}
    output = query(io, ["/usr/bin/apt-get", "--simulate", "remove", "--", *sorted(names)], root)
    found = set()
    for line in output.splitlines():
        if not line.startswith(("Inst ", "Conf ", "Remv ", "Purg ")):
            continue
        match = re.fullmatch(r"Remv ([a-z0-9][a-z0-9+.-]*)(?: \[([^]]+)\])?", line)
        if not match or match[1] in found:
            raise ValueError("The removal would alter another package")
        found.add(match[1])
    if found != names:
        raise ValueError("The APT removal closure includes unowned packages")
    require_idle(io, packages)
    return Plan(
        summary="Remove the reviewed application packages",
        resources=sorted(rows, key=lambda r: r.identity),
        warnings=["Package removal preserves configuration and user data."],
    )


def uninstall_plan(
    io: WorkerThreadIO,
    holdings: tuple[Resource, ...],
    folder: Path,
    retired_name: str | None = None,
) -> Plan:
    packages = Packages.model_validate_json((folder / "apt.json").read_bytes())
    if retired_name is not None and retired_name not in packages.retired_names:
        raise ValueError("Select a package from the protected retired list")
    selection = [
        Resource(
            kind=PackageResource.PACKAGE,
            identity=r.identity,
            effect=ResourceEffect.REMOVE,
            ownership=ResourceOwnership.CREATED,
            before=r.after,
            cleanup=True,
        )
        for r in holdings
        if r.kind == PackageResource.PACKAGE
        and packages.accepts_removal(r.identity)
        and (retired_name is None or r.identity == retired_name)
        and r.ownership == ResourceOwnership.CREATED
        and r.cleanup
        and r.after is not None
    ]
    if not selection:
        return Plan(
            outcome=Outcome.NO_CHANGES,
            summary="No owned application packages to remove.",
        )
    return removal(io, resource_root(), packages, selection)


def verify_packages(io: WorkerThreadIO, plan: Plan) -> Result:
    versions = installed_versions(io, (row.identity for row in plan.resources))
    good = bool(plan.resources) and all(
        (versions[row.identity] is None)
        if row.effect == ResourceEffect.REMOVE
        else (row.after is not None and versions[row.identity] == row.after)
        for row in plan.resources
    )
    return Result.observed(
        outcome=Outcome.COMPLETE if good else Outcome.PARTIAL,
        message="Package versions verified" if good else "Debian package state differs",
        resources=plan.resources,
    )


class PackageCatalog(Inputs):
    plugin_id: Identifier
    version: str
    release_digest: Digest
    relative: str
    sha256: Digest


def catalog_path(io: WorkerThreadIO, plugin_id: str, release_digest: str) -> Path:
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", plugin_id):
        raise ValueError("Invalid package catalog owner")
    relative = f"package_catalogs/{plugin_id}.json"
    descriptor = INSTALLED / relative
    if not descriptor.exists():
        raise OperationError(
            FailureReport(
                code=ErrorCode.NATIVE_EXECUTOR_MISSING,
                stage="package_catalog",
                plugin_id=plugin_id,
                message=(
                    f"Install the native package catalog for {plugin_id} release {release_digest}."
                ),
            )
        )
    require_installed_resource(io, descriptor, relative)
    binding = PackageCatalog.model_validate_json(descriptor.read_bytes())
    if binding.plugin_id != plugin_id or binding.release_digest != release_digest:
        raise OperationError(
            FailureReport(
                code=ErrorCode.NATIVE_EXECUTOR_VERSION_MISMATCH,
                stage="package_catalog",
                plugin_id=plugin_id,
                message=f"Required {plugin_id} release {release_digest}. "
                f"Installed catalog {binding.version} ({binding.release_digest}).",
            )
        )
    path = INSTALLED / binding.relative
    if not path.is_relative_to(INSTALLED / "plugins" / plugin_id):
        raise ValueError("Package catalog is outside its owning plugin")
    require_installed_resource(io, path, binding.relative)
    if hashlib.sha256(path.read_bytes()).hexdigest() != binding.sha256:
        raise ValueError("Installed package catalog digest differs from its native descriptor")
    return path


def apply_packages(
    io: WorkerThreadIO, plugin_id: str, release_digest: str, action_id: str, plan: Plan
) -> None:
    approval = Approval.model_validate(
        {
            "plugin_id": plugin_id,
            "release_digest": release_digest,
            "action_id": action_id,
            "plan": plan,
        }
    )
    run_native_play(
        io,
        plugin_id,
        "@apt",
        {"approval": approval.model_dump(mode="json")},
        "sudo",
    )


def privileged(io: WorkerThreadIO, approval: Approval) -> None:
    if os.geteuid() != 0 or not current_target(io)[1]:
        raise ValueError("Unsupported package execution context")
    source = catalog_path(io, approval.plugin_id, approval.release_digest)
    packages = Packages.model_validate_json(source.read_bytes())
    if approval.action_id in SERVICE_TRANSITIONS:
        if (
            approval.plan != service_plan(io, approval.action_id, packages)
            or approval.plan.outcome != Outcome.READY
            or not packages.service
        ):
            raise ValueError("Service facts changed after confirmation")
        verb = SERVICE_TRANSITIONS[ServiceAction(approval.action_id)][0]
        rc = io.command(
            ["/usr/bin/systemctl", "--system", "--no-ask-password", verb, packages.service],
            cancellation=CancellationPolicy.SAFE_BOUNDARY,
            check=False,
            stream_output=True,
        )
        if (
            rc.returncode
            or service_plan(io, approval.action_id, packages).outcome != Outcome.NO_CHANGES
        ):
            raise ValueError("System service transition requires inspection")
        return
    with tempfile.TemporaryDirectory(prefix="setup-system-pkg-", dir="/run") as directory:
        stage = Path(directory)
        os.chmod(stage, 0o711)
        removing = approval.action_id in REMOVALS
        if approval.action_id is PackageAction.REMOVE_RETIRED:
            packages.check_retired_selection(approval.plan.resources)
        confirmed = (
            removal(io, INSTALLED, packages, approval.plan.resources)
            if removing
            else resolve(io, INSTALLED, stage, source.parent, packages)
        )
        if confirmed != approval.plan or confirmed.outcome != Outcome.READY:
            raise ValueError("Package plan changed at privilege boundary")
        receipt = stage / "approval.json"
        receipt.write_text(approval.model_dump_json())
        receipt.chmod(0o600)
        hook = f"{NATIVE_PYTHON} -I -B -m setup_plugin_debian.adapters.apt check {stage}"
        if removing:
            io.command(
                [
                    "/usr/bin/apt-get",
                    "-o",
                    "DPkg::Pre-Install-Pkgs::=" + hook,
                    "-o",
                    f"DPkg::Tools::Options::{NATIVE_PYTHON}::Version=3",
                    "--assume-yes",
                    "remove",
                    "--",
                    *[r.identity for r in confirmed.resources],
                ],
                check=True,
                env=apt_environment(INSTALLED),
                stdin=subprocess.DEVNULL,
                output_fd=sys.stderr.fileno(),
                cancellation=CancellationPolicy.SAFE_BOUNDARY,
            )
            return
        targets = (
            [str(p) for p in stage.glob("*.deb")] if packages.release else packages.candidates()
        )
        if len(targets) != len(packages.names):
            raise ValueError("Reviewed package archive unavailable")
        args = [
            "/usr/bin/apt-get",
            *options(INSTALLED, stage, source.parent, packages),
            "-o",
            "DPkg::Pre-Install-Pkgs::=" + hook,
            "-o",
            f"DPkg::Tools::Options::{NATIVE_PYTHON}::Version=3",
            "--assume-yes",
            "--no-remove",
            "--no-install-recommends",
            "install",
            "--",
            *targets,
        ]
        with defer_services(Path("/usr/sbin/policy-rc.d")):
            io.command(
                args,
                check=True,
                stdin=subprocess.DEVNULL,
                output_fd=sys.stderr.fileno(),
                cancellation=CancellationPolicy.SAFE_BOUNDARY,
                cwd="/",
                env=apt_environment(INSTALLED),
            )


def check(io: WorkerThreadIO, stage: Path) -> None:
    if (
        os.geteuid() != 0
        or stage.parent != Path("/run")
        or not re.fullmatch(r"setup-system-pkg-[a-zA-Z0-9_-]+", stage.name)
    ):
        raise ValueError("Unapproved package staging path")
    receipt = stage / "approval.json"
    protected(receipt, directory=False)
    approval = Approval.model_validate_json(receipt.read_bytes())
    package_file = catalog_path(io, approval.plugin_id, approval.release_digest)
    packages = Packages.model_validate_json(package_file.read_bytes())
    if any(
        r.identity in packages.names and r.before is not None and r.before != r.after
        for r in approval.plan.resources
    ):
        require_idle(io, packages)
    if approval.action_id is PackageAction.REMOVE_RETIRED:
        packages.check_retired_selection(approval.plan.resources)
    verify_hook(io, stage, approval)
    if approval.action_id in REMOVALS and packages.removal_guard:
        if any(not packages.accepts_removal(r.identity) for r in approval.plan.resources):
            raise ValueError("Removal guard belongs to a different package")
        guard = package_file.parent.parent / "adapters" / packages.removal_guard
        require_installed_resource(io, guard, guard.relative_to(INSTALLED).as_posix())
        io.command(
            [str(NATIVE_PYTHON), "-I", "-B", str(guard)],
            timeout=30,
            stdin=subprocess.DEVNULL,
            env=apt_environment(INSTALLED),
            cwd="/",
            stream_output=True,
        )


def verify_hook(io: WorkerThreadIO, stage: Path, approval: Approval) -> None:
    expected = {r.identity: r for r in approval.plan.resources if r.before != r.after}
    stream = iter(sys.stdin)
    if next(stream, "").strip() != "VERSION 3":
        raise ValueError("APT must support its version 3 pre-install hook")
    for line in stream:
        if not line.strip():
            break
    seen: set[tuple[str, str]] = set()
    unpacked: dict[str, list[str]] = {}
    arch, supported = current_target(io)
    if not supported:
        raise ValueError("Unsupported native package architecture")
    for line in stream:
        fields = line.rstrip().split(maxsplit=8)
        if len(fields) != 9:
            raise ValueError("Invalid package action")
        name, old, old_arch, _, direction, selected, native_arch, _, action = fields
        resource = expected.get(name)
        if approval.action_id in REMOVALS:
            if (
                resource is None
                or resource.effect != ResourceEffect.REMOVE
                or not resource.before
                or action != "**REMOVE**"
                or old != resource.before
                or selected != "-"
                or old_arch not in {arch, "all"}
                or (name, "remove") in seen
            ):
                raise ValueError("Unapproved dpkg removal")
            seen.add((name, "remove"))
            continue
        if resource is None or resource.after is None or native_arch not in {arch, "all"}:
            raise ValueError("Unapproved dpkg action")
        # APT describes both unpack and configure before running dpkg, so both
        # rows report the same current and selected versions and architectures.
        old_arches = {"-"} if resource.before is None else {native_arch, "all"}
        if (
            old != (resource.before or "-")
            or selected != resource.after
            or direction != "<"
            or old_arch not in old_arches
        ):
            raise ValueError(f"Unapproved dpkg version or architecture transition for {name}")
        checksum = resource.source_sha256
        if not checksum:
            raise ValueError("Missing confirmed archive digest")
        phase = "configure" if action == "**CONFIGURE**" else "install"
        if (name, phase) in seen:
            raise ValueError(f"Duplicate dpkg {phase} action for {name}")
        transition = fields[1:-1]
        if phase == "configure":
            if unpacked.get(name) != transition:
                raise ValueError(f"dpkg configure does not match the reviewed unpack for {name}")
        else:
            path = Path(action)
            if (
                not (path.is_relative_to(stage / "archives") or path.parent == stage)
                or path.suffix != ".deb"
            ):
                raise ValueError("Unapproved dpkg input")
            protected(path, directory=False)
            with path.open("rb") as archive:
                if hashlib.file_digest(archive, "sha256").hexdigest() != checksum:
                    raise ValueError("Package archive no longer matches its signed index")
            unpacked[name] = transition
        seen.add((name, phase))
    if seen != {
        (name, phase)
        for name in expected
        for phase in (("remove",) if approval.action_id in REMOVALS else ("configure", "install"))
    }:
        raise ValueError("Actual dpkg package closure differs")


def service_plan(io: WorkerThreadIO, action: str, packages: Packages) -> Plan:
    if not packages.service or action not in SERVICE_TRANSITIONS:
        raise ValueError("Unapproved service action")
    facts = unit_info(io, packages.service)
    if facts["LoadState"] != "loaded":
        return Plan(
            outcome=Outcome.BLOCKED, summary="Install and review the protected system unit first"
        )
    active = facts["ActiveState"]
    desired = SERVICE_TRANSITIONS[ServiceAction(action)][1]
    return Plan(
        outcome=Outcome.NO_CHANGES if active == desired else Outcome.READY,
        summary=f"Set system unit {packages.service} to {desired}",
        resources=[
            Resource(
                kind=PackageResource.SERVICE,
                identity="system/" + packages.service,
                ownership=ResourceOwnership.MODIFIED,
                before=active,
                after=desired,
            )
        ],
        warnings=["Review active workloads before changing this system service."],
    )


cli = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


@cli.command("apply")
def apply_command() -> None:
    anyio.run(native_call, lambda io: _apply_command(io))


def _apply_command(
    io: WorkerThreadIO,
) -> None:
    """Apply a bounded, approved package transaction from standard input."""
    raw = sys.stdin.buffer.read(262145)
    if len(raw) > 262144:
        raise ValueError("Package approval exceeds request size limit")
    privileged(io, Authorization.model_validate_json(raw).approval)


@cli.command("check")
def check_command(path: Path) -> None:
    anyio.run(native_call, lambda io: _check_command(io, path))


def _check_command(io: WorkerThreadIO, path: Path) -> None:
    """Check the reviewed package state for a transaction hook."""
    check(io, path)


if __name__ == "__main__":
    try:
        cli()
    except Exception as exc:
        from setup_system_sdk.adapters.failure_reporting import describe_failure, failure_report

        typer.echo(describe_failure(failure_report(exc, stage="native_execution")), err=True)
        raise SystemExit(1) from exc
