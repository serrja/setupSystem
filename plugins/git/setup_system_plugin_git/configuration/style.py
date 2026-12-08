"""Serialize the Git color and alias defaults using Git's config syntax."""

from __future__ import annotations

from configparser import ConfigParser
from io import StringIO

from setup_system_plugin_git.configuration.defaults import STYLE_SECTIONS


class GitConfig(ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def style_fragment() -> bytes:
    config = GitConfig(interpolation=None)
    config.read_dict(STYLE_SECTIONS)
    with StringIO() as output:
        config.write(output)
        # Keep the bytes of previously published fragments stable.
        lines = (f"    {line}" if "=" in line else line for line in output.getvalue().splitlines())
        return ("\n".join(lines).rstrip() + "\n").encode()
