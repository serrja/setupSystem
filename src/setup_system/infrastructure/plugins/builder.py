"""Build an isolated worker at its final location using reviewed wheels only."""

import fcntl
from dataclasses import dataclass
from pathlib import Path

from setup_system_sdk.adapters.process_logs import diagnostic_directory, run_logged
from setup_system_sdk.adapters.processes import ProcessRunner
from setup_system_sdk.ports.process import ProcessSpec

from setup_system.domain.releases import ReleaseRecord
from setup_system.infrastructure.plugins.activation_errors import ActivationStage
from setup_system.infrastructure.plugins.pending_generation import directory_fd
from setup_system.infrastructure.plugins.runtime_target import RuntimeTarget


@dataclass(frozen=True)
class EnvironmentBuilder:
    uv: str
    venv: Path
    directory: Path
    target: RuntimeTarget

    @property
    def python(self) -> str:
        return str(self.venv / "bin/python")

    async def run(self, args: tuple[str, ...], stage: ActivationStage) -> None:
        # An orphaned installer retains this inode lease until it exits.
        with directory_fd(self.venv.parent) as lease:
            fcntl.flock(lease, fcntl.LOCK_SH | fcntl.LOCK_NB)
            spec = ProcessSpec(
                args,
                cwd=self.directory,
                pass_fds=(lease,),
                env={
                    "PATH": "/usr/bin:/bin",
                    "HOME": str(self.directory),
                    "TMPDIR": str(self.directory),
                    "LC_ALL": "C.UTF-8",
                    "UV_NO_CONFIG": "1",
                    "UV_NO_PROGRESS": "1",
                },
            )
            await run_logged(ProcessRunner(), spec, folder=diagnostic_directory(), stage=stage)

    async def uv_command(self, stage: ActivationStage, *args: str) -> None:
        await self.run((self.uv, "--offline", "--no-config", "--no-cache", *args), stage)

    async def create(self) -> None:
        await self.uv_command(
            ActivationStage.CREATE,
            "venv",
            "--no-python-downloads",
            "--python",
            str(self.target.executable),
            str(self.venv),
        )

    async def install(self, release: ReleaseRecord) -> None:
        wheels = (str(self.directory / wheel.name) for wheel in release.wheels)
        await self.uv_command(
            ActivationStage.INSTALL,
            "pip",
            "install",
            "--no-index",
            "--no-build",
            "--find-links",
            str(self.directory),
            "--no-python-downloads",
            "--link-mode",
            "hardlink",
            "--python",
            self.python,
            *wheels,
        )

    async def check(self) -> None:
        await self.uv_command(ActivationStage.DEPENDENCIES, "pip", "check", "--python", self.python)
