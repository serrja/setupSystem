"""Provision the reviewed uv release used to build offline Python environments."""

from __future__ import annotations

import hashlib
import io
import shutil
import tarfile
from pathlib import Path

import httpx

from plugins.debian.tooling.models.uv_release import UvRelease
from setup_system.configuration.download_settings import DownloadSettings
from setup_system.sdk.system import DownloadPolicy
from setup_system.standalone import DownloadClient
from setup_system.types.release_url import release_url

VERSION = "0.12.15"
GITHUB_RELEASE_HOSTS = frozenset(
    {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
)
ARCHIVES = {
    "x86_64": "f97935763c04be3e692460a7aaeaaab8fc3b78fcf8b389da820b38ae7423a638",
    "aarch64": "0e9a3499b0587d449c9ff684c0160da607826e4af1cee220bc87f378702d3e08",
}
LIMIT = 32 * 1024 * 1024


def linux_release(architecture: str) -> UvRelease:
    if architecture not in ARCHIVES:
        raise ValueError(f"No reviewed uv installer for Linux {architecture}")
    return UvRelease(
        archive_name=f"uv-{architecture}-unknown-linux-gnu", digest=ARCHIVES[architecture]
    )


async def download(release: UvRelease) -> bytes:
    url = (
        f"https://github.com/astral-sh/uv/releases/download/{VERSION}/{release.archive_name}.tar.gz"
    )
    transfer = DownloadSettings(
        allowed_origins=tuple(
            release_url.validate_python("https://" + host) for host in GITHUB_RELEASE_HOSTS
        ),
        timeout_seconds=30,
        maximum_bytes=LIMIT,
        chunk_bytes=64 * 1024,
        redirect_limit=5,
        max_attempts=3,
        retry_delay=0.25,
        max_retry_delay=3,
        total_timeout_seconds=180,
        transfer_budget=LIMIT,
        transfer_chunk_bytes=64 * 1024,
    )
    async with httpx.AsyncClient(trust_env=False) as http:
        return await DownloadClient(http, transfer).read(
            url,
            DownloadPolicy(allowed_hosts=GITHUB_RELEASE_HOSTS, max_bytes=LIMIT, timeout=30),
            digest=release.digest,
        )


def unpack(release: UvRelease, payload: bytes, stage: Path) -> Path:
    if hashlib.sha256(payload).hexdigest() != release.digest:
        raise ValueError("The uv download differs from its trusted release digest")
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
        member = archive.getmember(f"{release.archive_name}/uv")
        if not member.isfile() or not 0 < member.size <= 128 * 1024 * 1024:
            raise ValueError("Invalid uv executable in release archive")
        stream = archive.extractfile(member)
        if stream is None:
            raise ValueError("Missing uv executable")
        binary = stage / "uv"
        with stream, binary.open("xb") as target:
            shutil.copyfileobj(stream, target)
        binary.chmod(0o700)
        return binary
