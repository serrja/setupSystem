"""Prepare a verified private uv executable for an explicit extension activation."""

from __future__ import annotations

import asyncio
import hashlib
import os
import platform
import stat
import tempfile
from pathlib import Path

from platformdirs import user_cache_path
from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.posix.system_paths import protected
from setup_system_sdk.adapters.uv import LIMIT, UvRelease


async def executable(stage: Path) -> str:
    managed = os.environ.get("SETUP_SYSTEM_UV")
    if managed:
        binary = Path(managed)
        protected(binary, directory=False)
        receipt = binary.with_name("uv.sha256")
        protected(receipt, directory=False)
        with binary.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if receipt.read_text() != f"{actual}  uv\n":
            raise ValueError("The package-managed uv executable differs from its digest")
        return str(binary)
    arch = platform.machine()
    if platform.system() != "Linux":
        raise ValueError("Install uv for this platform before activating an extension")
    release = UvRelease.linux(arch)
    cache = user_cache_path("setup-system") / "uv"
    archive = cache / f".uv-{release.digest}.tar.gz"

    def cached() -> bytes:
        if not cache.is_absolute() or cache.resolve() != cache:
            raise ValueError("The uv cache must be a real absolute directory")
        cache.mkdir(parents=True, exist_ok=True, mode=0o700)
        info = cache.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError("The uv cache must be owned by the current user")
        with os.fdopen(os.open(archive, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as fp:
            info = os.fstat(fp.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > LIMIT:
                raise ValueError("Expected a bounded uv release archive")
            return fp.read(LIMIT + 1)

    downloaded = False
    try:
        payload = await run_sync(cached)
    except FileNotFoundError:
        payload = await release.download()
        downloaded = True

    def prepare() -> str:
        binary = release.unpack(payload, stage)
        if downloaded:
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as fp:
                temporary = Path(fp.name)
                try:
                    fp.write(payload)
                    fp.flush()
                    os.replace(temporary, archive)
                finally:
                    temporary.unlink(missing_ok=True)

        return str(binary)

    pending = asyncio.create_task(run_sync(prepare))
    try:
        return await asyncio.shield(pending)
    except asyncio.CancelledError:
        await pending
        raise
