"""Select the interpreter used by both wheel verification and environment creation."""

import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from packaging.markers import default_environment
from packaging.tags import Tag, sys_tags


@dataclass(frozen=True)
class RuntimeTarget:
    executable: Path
    tags: frozenset[Tag]
    markers: tuple[tuple[str, str], ...]

    @classmethod
    @cache
    def selected(cls) -> "RuntimeTarget":
        # uv creates every worker with this exact interpreter and downloads are disabled.
        markers = tuple((key, str(value)) for key, value in default_environment().items())
        return cls(Path(sys.executable), frozenset(sys_tags()), markers)

    @property
    def description(self) -> str:
        markers = dict(self.markers)
        return (
            f"{markers['implementation_name']} {markers['python_full_version']} "
            f"({markers['sys_platform']} {markers['platform_machine']})"
        )
