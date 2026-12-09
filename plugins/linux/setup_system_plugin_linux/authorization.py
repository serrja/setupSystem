"""Authorize one reviewed operation through the protected deployment helper."""

from __future__ import annotations

import asyncio
import os
import pwd
import re
import tempfile
import time
from pathlib import Path

import anyio
import pexpect

from setup_system.sdk.access import AuthorizationChallenge, Interaction, NativeAction
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors import SetupError
from setup_system.sdk.errors.process import CaptureLimitError
from setup_system.sdk.models.process_result import ProcessResult
from setup_system.sdk.paths import UserPaths
from setup_system.sdk.plugins import Outcome, Result
from setup_system_plugin_linux.configuration.settings import Settings
from setup_system_plugin_linux.errors.authorization import (
    ERROR_AUTHORIZATION_ACCOUNT,
    ERROR_AUTHORIZATION_HELPER,
    ERROR_AUTHORIZATION_REJECTED,
    ERROR_AUTHORIZATION_REQUEST_TOO_LARGE,
    NativeActionFailedError,
)

from .posix.system_paths import protected

_HELPER = Path("/var/lib/setup-system/python/bin/setup-system-native")
_LOCK = Path("/run/setup-system")
_PROMPT = rb"(?m)^(?:BECOME|SUDO) password: $"


def _execute(action: NativeAction, interact: Interaction, settings: Settings) -> bool:
    with tempfile.TemporaryDirectory(prefix="setup-system-action-") as directory:
        request = Path(directory) / "request.json"
        payload = action.model_dump_json().encode()
        if len(payload) > 1024 * 1024:
            raise SetupError(ERROR_AUTHORIZATION_REQUEST_TOO_LARGE)
        request.write_bytes(payload)
        started = time.monotonic()
        child = pexpect.spawn(
            "/usr/bin/flock",
            ["-xn", str(_LOCK), str(_HELPER), str(request)],
            cwd="/",
            env={
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C.UTF-8",
                "HOME": str(action.user.home),
                "SETUP_SYSTEM_ENV_FILE": "/etc/setup-system/runtime.env",
            },
            timeout=None,
            maxread=settings.terminal_chunk_bytes,
        )
        output = bytearray()
        password: bytes | None = None
        chunk = re.compile(rb"(?s).{%d}(?=.{32})" % settings.terminal_chunk_bytes)
        try:
            while True:
                hit = child.expect([_PROMPT, pexpect.EOF, chunk], timeout=None)
                if isinstance(child.before, bytes):
                    output.extend(child.before)
                if hit == 1:
                    break
                if hit == 0:
                    if password is not None or child.getecho():
                        raise SetupError(ERROR_AUTHORIZATION_REJECTED)
                    reply = anyio.from_thread.run(
                        interact,
                        AuthorizationChallenge(
                            prompt="Authorize the system action with your account password."
                        ),
                    )
                    if reply is None:
                        return False
                    password = reply.get_secret_value()
                    if (
                        not password
                        or len(password) > settings.authorization_response_bytes
                        or any(byte < 32 or byte == 127 for byte in password)
                    ):
                        raise SetupError(ERROR_AUTHORIZATION_REJECTED)
                    child.sendline(password)
                elif isinstance(child.after, bytes):
                    output.extend(child.after)
                if len(output) > settings.authorization_capture_bytes:
                    # Keep draining an active package transaction. Report the exceeded budget
                    # after it exits, without treating truncated output as complete.
                    del output[settings.authorization_capture_bytes + 1 :]
        finally:
            child.close()

        if len(output) > settings.authorization_capture_bytes:
            if child.exitstatus != 0:
                error = CaptureLimitError()
                error.add_note(
                    f"Native child status: {child.exitstatus or -int(child.signalstatus or 0)}"
                )
                raise error
            raise CaptureLimitError()
        if child.exitstatus != 0:
            status = child.exitstatus
            if status is None:
                if child.signalstatus is None:
                    raise SetupError(ERROR_AUTHORIZATION_HELPER)
                status = -int(child.signalstatus)
            if child.pid is None:
                raise SetupError(ERROR_AUTHORIZATION_HELPER)
            raise NativeActionFailedError(
                ProcessResult(
                    pid=child.pid,
                    returncode=status,
                    stdout=None,
                    stderr=bytes(output),
                    duration_seconds=time.monotonic() - started,
                )
            )
        return True


class LinuxAuthorization:
    def check(self, user: UserPaths) -> None:
        uid = os.getuid()
        if uid == 0 or uid != os.geteuid():
            raise SetupError(ERROR_AUTHORIZATION_ACCOUNT)
        account = pwd.getpwuid(uid)
        if user.home.resolve(strict=True) != Path(account.pw_dir).resolve(strict=True):
            raise SetupError(ERROR_AUTHORIZATION_ACCOUNT)
        protected(_LOCK)
        protected(_HELPER, directory=False)
        if not os.access(_HELPER, os.X_OK):
            raise SetupError(ERROR_AUTHORIZATION_HELPER)

    async def execute(
        self, action: NativeAction, interact: Interaction, settings: PluginSettings
    ) -> Result:
        self.check(action.user)
        authorized = await anyio.to_thread.run_sync(
            _execute, action, interact, Settings.model_validate(settings)
        )
        if not authorized:
            return Result(outcome=Outcome.CANCELLED, message="System authorization cancelled")
        return Result(outcome=Outcome.COMPLETE, message="The system helper completed")


class NativeProcess:
    async def inherited(
        self,
        argv: list[str],
        *,
        cwd: Path | None,
        env: dict[str, str],
        stdin: int | None,
        output_fd: int | None,
        pass_fds: tuple[int, ...],
    ) -> int:
        """Run an explicitly granted native call attached to the helper's terminal."""
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            env=env,
            stdin=stdin,
            stdout=output_fd,
            stderr=output_fd,
            pass_fds=pass_fds,
        )
        return await process.wait()
