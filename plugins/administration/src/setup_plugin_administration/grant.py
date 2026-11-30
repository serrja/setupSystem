"""Bind sudo membership to one interactive account, policy and boot identity."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import anyio
import typer
from pydantic import ValidationError
from setup_system_debian_platform.native import (
    INSTALLED,
    NATIVE_ANSIBLE,
    NATIVE_PYTHON,
    current_boot_identity,
    current_target,
    require_installed_resource,
)
from setup_system_sdk.adapters.worker_thread import WorkerThreadIO, native_call
from setup_system_sdk.contracts.enums.operation import CancellationPolicy

from .account import (
    read_account,
    verify_effective_access,
    verify_policy,
)
from .models import ADMIN_REQUEST_BYTES, AdminAccount, AdminIntent, GrantConfirmation

RELATIVE = "plugins/administration/setup_plugin_administration"
cli = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


def fingerprint(io: WorkerThreadIO, account: AdminAccount, boot: str | None = None) -> str:
    return hashlib.sha256(
        (boot if boot is not None else current_boot_identity(io)).encode("ascii")
        + account.model_dump_json().encode()
    ).hexdigest()


def observe(io: WorkerThreadIO, username: str) -> AdminAccount:
    if not current_target(io)[1]:
        raise ValueError("Sudo onboarding requires a supported Debian 13 target.")
    return read_account(AdminIntent(username=username))


def append(io: WorkerThreadIO, username: str, before: str, after: str) -> None:
    """Use the public user module in a transient service with account creation disabled."""
    if os.geteuid() != 0:
        raise ValueError("Authenticate through su for the reviewed grant.")
    require_installed_resource(io, Path(__file__), f"{RELATIVE}/grant.py")
    verify_policy(io)
    account = observe(io, username)
    if (
        account.member
        or fingerprint(io, account) != before
        or fingerprint(io, account.validated(member=True)) != after
    ):
        raise ValueError("The account or confirmed grant changed. Preview again.")
    # The public user module has no existing-only switch. Hide Debian's account
    # creators in the service mount namespace, including during concurrent deletion.
    io.command(
        [
            "/usr/bin/systemd-run",
            "--quiet",
            "--pipe",
            "--wait",
            "--collect",
            "--property=PrivateTmp=yes",
            "--property=InaccessiblePaths=/usr/sbin/useradd -/usr/sbin/adduser -/usr/sbin/luseradd",
            "--property=WorkingDirectory=/",
            "--property=Environment=ANSIBLE_CONFIG=/usr/lib/setup-system/ansible.cfg",
            str(NATIVE_PYTHON),
            "-I",
            "-B",
            str(NATIVE_ANSIBLE),
            "-i",
            "localhost,",
            "-c",
            "local",
            str(INSTALLED / RELATIVE / "resources/membership.yml"),
            "-e",
            f"selected_user={account.username}",
            "-e",
            f"before_digest={before}",
        ],
        stdin=subprocess.DEVNULL,
        output_fd=sys.stderr.fileno(),
        cancellation=CancellationPolicy.SAFE_BOUNDARY,
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root", "LC_ALL": "C"},
        check=True,
    )
    observed = observe(io, username)
    if fingerprint(io, observed) != after:
        raise ValueError("Account identity, other groups or membership changed during the grant.")
    verify_policy(io)
    verify_effective_access(io, observed)


@cli.command("check-existing")
def check_existing(username: str, expected_fingerprint: str) -> None:
    anyio.run(native_call, lambda io: _check_existing(io, username, expected_fingerprint))


def _check_existing(io: WorkerThreadIO, username: str, expected_fingerprint: str) -> None:
    """Confirm the reviewed account still exists before granting access."""
    require_installed_resource(io, Path(__file__), f"{RELATIVE}/grant.py")
    account = observe(io, username)
    if account.member or fingerprint(io, account) != expected_fingerprint:
        raise typer.Exit(1)


def _confirmation() -> GrantConfirmation:
    data = sys.stdin.buffer.read(ADMIN_REQUEST_BYTES + 1)
    if len(data) > ADMIN_REQUEST_BYTES:
        raise ValueError("Administrative confirmation exceeds the supported size.")
    return GrantConfirmation.model_validate_json(data)


@cli.command("grant-sudo")
def grant_sudo() -> None:
    anyio.run(native_call, lambda io: _grant_sudo(io))


def _grant_sudo(
    io: WorkerThreadIO,
) -> None:
    """Apply one authenticated, reviewed sudo membership change."""
    confirmed = _confirmation()
    append(io, confirmed.username, confirmed.before_digest, confirmed.after_digest)


@cli.command("verify-sudo")
def verify_sudo() -> None:
    anyio.run(native_call, lambda io: _verify_sudo(io))


def _verify_sudo(
    io: WorkerThreadIO,
) -> None:
    """Check that the confirmed account still has effective sudo access."""
    confirmed = _confirmation()
    account = observe(io, confirmed.username)
    if (
        not account.member
        or fingerprint(io, account) != confirmed.before_digest
        or confirmed.after_digest != confirmed.before_digest
    ):
        raise ValueError("Sudo membership or identity changed since confirmation.")
    verify_policy(io)
    verify_effective_access(io, account)


def main() -> None:
    try:
        cli()
    except (OSError, ValueError, ValidationError, subprocess.SubprocessError) as exc:
        from setup_system_sdk.adapters.failure_reporting import describe_failure, failure_report

        typer.echo(describe_failure(failure_report(exc, stage="native_execution")), err=True)
        raise SystemExit(1) from exc
