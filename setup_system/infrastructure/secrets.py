"""Use Secret Service for extension-scoped credentials."""

from __future__ import annotations

from uuid import UUID, uuid4

import anyio
from keyring.backend import KeyringBackend
from keyring.errors import KeyringError
from pydantic import SecretStr

from setup_system.sdk.configuration import validate_plugin_id
from setup_system.sdk.errors.catalog import SecretUnavailableError


def _service(plugin: str) -> str:
    return "setup-system/" + validate_plugin_id(plugin)


def _backend() -> KeyringBackend:
    from keyring.backends.SecretService import Keyring

    implementation: type[KeyringBackend] = Keyring
    backend = implementation()
    if backend.priority <= 0:
        raise SecretUnavailableError()
    return backend


async def store_secret(plugin: str, secret: SecretStr) -> UUID:
    reference = uuid4()

    def save() -> None:
        _backend().set_password(_service(plugin), str(reference), secret.get_secret_value())

    try:
        await anyio.to_thread.run_sync(save)
    except (ImportError, KeyringError, RuntimeError) as error:
        raise SecretUnavailableError() from error
    return reference


async def read_secret(plugin: str, reference: UUID) -> SecretStr:
    def read() -> str | None:
        return _backend().get_password(_service(plugin), str(reference))

    try:
        value = await anyio.to_thread.run_sync(read)
    except (ImportError, KeyringError, RuntimeError) as error:
        raise SecretUnavailableError() from error
    if value is None:
        raise SecretUnavailableError()
    return SecretStr(value)
