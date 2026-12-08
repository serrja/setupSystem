from __future__ import annotations

from enum import StrEnum


class GitResource(StrEnum):
    REMOTE_KEY = "remote-key"
    PRIVATE_KEY = "ssh-private-key"
    PUBLIC_KEY = "ssh-public-key"
