"""Resolve the official Linux CLI archive and compare its published SHA-256."""

from __future__ import annotations

import base64
import hashlib
import json
import platform
import re
import tarfile
from io import BytesIO
from pathlib import Path

from setup_system_plugin_linux.files.file_publication import observe
from setup_system_plugin_linux.files.managed_files import apply_files
from setup_system_plugin_linux.files.user_storage import inside_home

from setup_system.sdk.plugins import (
    FileResourceKind,
    LifecycleAction,
    Outcome,
    Plan,
    Resource,
    ResourceOwnership,
    Result,
)
from setup_system.sdk.processes import ThreadIO
from setup_system.sdk.system import DownloadPolicy
from setup_system_plugin_codex.configuration.settings import Settings
from setup_system_plugin_codex.models.artifact import Artifact as Artifact

REPOSITORY = "https://github.com/openai/codex"


def binary(settings: Settings) -> Path:
    return inside_home(settings.executable)


def resolve(
    io: ThreadIO,
    settings: Settings,
) -> Artifact:
    arch = platform.machine()
    if platform.system() != "Linux" or arch not in {"aarch64", "x86_64"}:
        raise ValueError("No reviewed official CLI release for this platform")
    metadata = io.download(
        str(settings.release_api),
        DownloadPolicy(
            allowed_hosts=settings.release_hosts,
            max_bytes=settings.release_metadata_max_bytes,
            timeout=settings.release_download_timeout,
            follow_redirects=False,
        ),
    )
    release = io.release_info(metadata, "openai/codex")
    match = re.fullmatch(r"rust-v([0-9]+\.[0-9]+\.[0-9]+)", release.tag_name)
    if not match or release.prerelease or release.draft or not release.published_at:
        raise ValueError("No compatible stable Codex release")
    name = f"codex-{arch}-unknown-linux-musl"

    def asset(suffix: str) -> tuple[str, str]:
        return release.asset(name + "." + suffix)

    url, digest = asset("tar.gz")
    evidence_url, evidence_digest = asset("sigstore")
    evidence = io.download(
        evidence_url,
        DownloadPolicy(
            allowed_hosts=settings.release_hosts,
            max_bytes=settings.release_evidence_max_bytes,
            timeout=settings.release_download_timeout,
        ),
    )
    if hashlib.sha256(evidence).hexdigest() != evidence_digest:
        raise ValueError("Published binary digest evidence changed")
    entry = json.loads(
        base64.b64decode(json.loads(evidence)["rekorBundle"]["Payload"]["body"], validate=True)
    )
    if (
        entry.get("kind") != "hashedrekord"
        or entry["spec"]["data"]["hash"]["algorithm"] != "sha256"
    ):
        raise ValueError("Unknown upstream binary digest format")
    return Artifact(
        version=match[1],
        member=name,
        url=url,
        sha256=digest,
        binary_sha256=entry["spec"]["data"]["hash"]["value"],
    )


def plan(settings: Settings, action: str, artifact: Artifact) -> Plan:
    path = binary(settings)
    state = observe(path)
    before = state.sha256 if state else None
    if before and before != artifact.binary_sha256 and action != LifecycleAction.UPDATE:
        return Plan(
            outcome=Outcome.BLOCKED,
            summary="A different CLI already occupies the target. Review its installation source.",
        )
    return Plan(
        outcome=Outcome.NO_CHANGES if before == artifact.binary_sha256 else Outcome.READY,
        summary=(
            f"Install official Codex {artifact.version} ({artifact.member}). Archive SHA-256 "
            f"{artifact.sha256}."
        ),
        resources=[
            Resource(
                kind=FileResourceKind.FILE,
                identity=str(path),
                after=artifact.binary_sha256,
                before=before,
                ownership=ResourceOwnership.CREATED if not state else ResourceOwnership.MODIFIED,
                cleanup=not state,
                before_permissions=state.mode if state else None,
                permissions=0o700,
            )
        ],
    )


def install(io: ThreadIO, settings: Settings, action: str, reviewed: Plan) -> Result:
    artifact = resolve(io, settings)
    if plan(settings, action, artifact) != reviewed:
        return Result(outcome=Outcome.BLOCKED, message="CLI release or installed binary changed")
    archive = io.download(
        artifact.url,
        DownloadPolicy(
            allowed_hosts=settings.release_hosts,
            max_bytes=settings.release_archive_max_bytes,
            timeout=settings.release_download_timeout,
        ),
    )
    if hashlib.sha256(archive).hexdigest() != artifact.sha256:
        raise ValueError("Codex archive checksum differs")
    with tarfile.open(fileobj=BytesIO(archive), mode="r|gz") as tar:
        row = next(iter(tar), None)
        if (
            row is None
            or row.name != artifact.member
            or not row.isfile()
            or row.size > settings.release_binary_max_bytes
        ):
            raise ValueError("Unexpected official CLI archive member")
        stream = tar.extractfile(row)
        if stream is None:
            raise ValueError("CLI archive contains no regular program file")
        with stream:
            content = stream.read(row.size + 1)
        if len(content) != row.size or tar.next() is not None:
            raise ValueError("Unexpected additional archive payload")
    if hashlib.sha256(content).hexdigest() != artifact.binary_sha256:
        raise ValueError("Codex binary checksum differs from the published release")
    path = binary(settings)
    (approved_binary,) = reviewed.resources
    apply_files({path: content}, modes={path: 0o700}, expected={path: approved_binary.before})
    return Result(
        outcome=Outcome.CHANGED,
        message="Official CLI binary installed",
        resources=reviewed.resources,
    )
