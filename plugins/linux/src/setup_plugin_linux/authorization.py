"""Authorize one reviewed operation through the protected deployment helper."""

from __future__ import annotations

import asyncio
import os
import pwd
import tempfile
from pathlib import Path

import anyio
import pexpect

from setup_system.sdk.access import AuthorizationChallenge, Interaction, NativeAction
from setup_system.sdk.diagnostics import Redactor
from setup_system.sdk.paths import UserPaths
from setup_system.sdk.plugins import Outcome, Result

from .posix.system_paths import protected

_HELPER = Path("/usr/lib/setup-system/libexec/execute")
_PROMPT = rb"(?m)^(?:BECOME|SUDO) password: $"
_MAX_OUTPUT = 8 * 1024 * 1024


class LinuxAuthorization:
    def check(self, user: UserPaths) -> None:
        uid = os.getuid()
        if uid == 0 or uid != os.geteuid():
            raise PermissionError("Run setup-system as the intended non-root user")
        account = pwd.getpwuid(uid)
        if user.home.resolve(strict=True) != Path(account.pw_dir).resolve(strict=True):
            raise PermissionError("The home directory does not match the invoking account")
        protected(_HELPER, directory=False)
        if not os.access(_HELPER, os.X_OK):
            raise PermissionError("Install the protected system action helper")

    async def execute(self, action: NativeAction, interact: Interaction) -> Result:
        self.check(action.user)
        await anyio.to_thread.run_sync(self._execute, action, interact)
        return Result(outcome=Outcome.COMPLETE, message="The system helper completed")

    @staticmethod
    def _execute(action: NativeAction, interact: Interaction) -> None:
        with tempfile.TemporaryDirectory(prefix="setup-system-action-") as directory:
            request = Path(directory) / "request.json"
            payload = action.model_dump_json().encode()
            if len(payload) > 1024 * 1024:
                raise ValueError("The system action exceeds the request size limit")
            request.write_bytes(payload)
            child = pexpect.spawn(
                str(_HELPER),
                [str(request)],
                cwd="/",
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(action.user.home)},
                timeout=30,
                maxread=8192,
            )
            output = bytearray()
            password: bytes | None = None
            try:
                while True:
                    hit = child.expect([_PROMPT, pexpect.EOF, rb"(?s).{8192}"], timeout=None)
                    if isinstance(child.before, bytes):
                        output.extend(child.before)
                    if hit == 1:
                        break
                    if hit == 0:
                        if password is not None or child.getecho():
                            raise PermissionError("The system helper did not accept authorization")
                        reply = anyio.from_thread.run(
                            interact,
                            AuthorizationChallenge(
                                prompt="Authorize the system action with your account password."
                            ),
                        )
                        if reply is None:
                            raise PermissionError("Authorization cancelled")
                        password = reply.get_secret_value()
                        if (
                            not password
                            or len(password) > 1024
                            or any(byte < 32 or byte == 127 for byte in password)
                        ):
                            raise ValueError("Invalid authorization response")
                        child.sendline(password)
                    elif isinstance(child.after, bytes):
                        output.extend(child.after)
                    if len(output) > _MAX_OUTPUT:
                        # Keep draining an active package transaction. Report the exceeded budget
                        # after it exits, without treating truncated output as complete.
                        del output[_MAX_OUTPUT + 1 :]
            finally:
                child.close()
            if child.exitstatus != 0:
                safe = Redactor(
                    () if password is None else (password.decode(errors="replace"),)
                ).clean(output[:_MAX_OUTPUT].decode(errors="replace"))
                detail = (
                    "\n[Received output exceeded the diagnostic budget.]"
                    if len(output) > _MAX_OUTPUT
                    else ""
                )
                raise RuntimeError(
                    f"System helper failed with status {child.exitstatus}\n{safe}{detail}"
                )
            if len(output) > _MAX_OUTPUT:
                raise RuntimeError(
                    "System helper finished with output beyond the diagnostic budget"
                )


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
