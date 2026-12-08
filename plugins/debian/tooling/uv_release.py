"""Provision the reviewed uv release used to build offline Python environments."""

from __future__ import annotations

import hashlib
import io
import shutil
import tarfile
from pathlib import Path

from setup_system_plugin_debian.configuration.defaults import GITHUB_RELEASE_HOSTS

from setup_system.infrastructure.http import download_session
from setup_system.sdk.plugins import Inputs
from setup_system.sdk.system import DownloadPolicy

VERSION = "0.12.15"
ARCHIVES = {
    "x86_64": "f97935763c04be3e692460a7aaeaaab8fc3b78fcf8b389da820b38ae7423a638",
    "aarch64": "0e9a3499b0587d449c9ff684c0160da607826e4af1cee220bc87f378702d3e08",
}
LIMIT = 32 * 1024 * 1024


class UvRelease(Inputs):
    archive_name: str
    digest: str

    @classmethod
    def linux(cls, architecture: str) -> UvRelease:
        if architecture not in ARCHIVES:
            raise ValueError(f"No reviewed uv installer for Linux {architecture}")
        return cls(
            archive_name=f"uv-{architecture}-unknown-linux-gnu", digest=ARCHIVES[architecture]
        )

    async def download(self) -> bytes:
        url = f"https://github.com/astral-sh/uv/releases/download/{VERSION}/{self.archive_name}.tar.gz"
        async with download_session(LIMIT) as client:
            return await client.read(
                url,
                DownloadPolicy(
                    allowed_hosts=GITHUB_RELEASE_HOSTS,
                    max_bytes=LIMIT,
                    timeout=30,
                    total_timeout=180,
                ),
            )

    def unpack(self, payload: bytes, stage: Path) -> Path:
        if hashlib.sha256(payload).hexdigest() != self.digest:
            raise ValueError("The uv download differs from its trusted release digest")
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
            member = archive.getmember(f"{self.archive_name}/uv")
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
