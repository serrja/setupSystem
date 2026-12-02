"""Verify the installed host and its workspace dependencies outside the checkout."""

import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Annotated

import typer
from packaging.utils import canonicalize_name


def built_wheel(dist: Path, project: Path) -> Path:
    metadata = tomllib.loads(project.read_text())["project"]
    name = canonicalize_name(metadata["name"]).replace("-", "_")
    version = metadata["version"]
    matches = tuple(dist.glob(f"{name}-{version}-*.whl"))
    if len(matches) != 1:
        raise ValueError(f"Expected one built wheel for {name} {version}")
    return matches[0]


def main(dist: Annotated[Path, typer.Argument()]) -> None:
    dist = dist.resolve()
    checker = Path(__file__).with_name("verify-installed.py").resolve()
    sdk = built_wheel(dist, Path("sdk/pyproject.toml"))
    host = built_wheel(dist, Path("pyproject.toml"))
    with tempfile.TemporaryDirectory() as temp:
        cwd = Path(temp)
        python = cwd / "venv/bin/python"
        requirements = cwd / "requirements.txt"
        subprocess.run(
            [
                "uv",
                "export",
                "--locked",
                "--no-dev",
                "--package",
                "setup-system",
                "--no-emit-workspace",
                "--no-header",
                "--output-file",
                str(requirements),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            ["uv", "venv", "--python", sys.executable, str(python.parents[1])], cwd=cwd, check=True
        )
        subprocess.run(
            ["uv", "pip", "sync", "--require-hashes", "--python", str(python), str(requirements)],
            cwd=cwd,
            check=True,
        )
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                "--link-mode",
                "copy",
                "--python",
                str(python),
                str(sdk),
                str(host),
            ],
            cwd=cwd,
            check=True,
        )
        subprocess.run(
            [str(python), "-I", "-B", str(checker), "--wheel", str(host)],
            cwd=cwd,
            env={
                **os.environ,
                "HOME": str(cwd),
                "PATH": str(python.parent) + os.pathsep + os.environ["PATH"],
            },
            check=True,
        )


if __name__ == "__main__":
    typer.run(main)
