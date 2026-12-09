"""A read capability bound to the calling extension's keyring namespace."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from uuid import UUID

from pydantic import SecretStr

type SecretReader = Callable[[UUID], Awaitable[SecretStr]]
