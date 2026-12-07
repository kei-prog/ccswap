"""Linux Secret Service access via the ``secret-tool`` CLI.

A small wrapper around libsecret's ``secret-tool`` utility for storing generic
secrets under the ``org.freedesktop.Secret.Generic`` schema, mirroring
``zalando/go-keyring`` (used by Antigravity CLI on Linux):

- Attributes are ``service <service> username <account>``.
- The item label defaults to ``Password for '<account>' on '<service>'``.
- ``set_password`` pipes the secret through ``secret-tool store``'s stdin so it
  never appears in process argv.
- ``get_password`` runs ``secret-tool lookup`` and treats exit code 1 with
  empty stdout and stderr as "not found" (returns ``None``); any error message
  on stderr, other non-zero exit, timeout, or missing binary raises so callers
  never mistake a locked or unreachable Secret Service for a missing item.

This module is import-safe on every platform (it only shells out at call time);
its functions are only meaningful on Linux desktops with a Secret Service
daemon (e.g. GNOME Keyring, KWallet, KeePassXC).
"""

from __future__ import annotations

import os
import shutil
import subprocess

from ccswap import spawn

_TIMEOUT = 5.0
_SYSTEM_SECRET_TOOL = "/usr/bin/secret-tool"


class SecretServiceError(Exception):
    """A ``secret-tool`` invocation failed for a reason other than "not found"."""


class SecretServiceTimeout(SecretServiceError):
    """A ``secret-tool`` invocation did not finish within its time limit."""


SECRET_SERVICE_ERRORS = (SecretServiceError, subprocess.TimeoutExpired, OSError)


def _resolve_secret_tool() -> str:
    """Return the path to ``secret-tool``, preferring ``/usr/bin/secret-tool``."""
    if os.path.isfile(_SYSTEM_SECRET_TOOL) and os.access(_SYSTEM_SECRET_TOOL, os.X_OK):
        return _SYSTEM_SECRET_TOOL
    resolved = shutil.which("secret-tool")
    if resolved:
        return resolved
    raise SecretServiceError("secret-tool is not installed")


def get_password(
    service: str, account: str, timeout: float | None = None
) -> str | None:
    """Return the stored secret, or ``None`` if no matching item exists.

    ``secret-tool lookup`` exits 1 with empty stdout and stderr when no item
    matches; any stderr output or other non-zero exit indicates a Secret
    Service / D-Bus failure and raises :class:`SecretServiceError`.
    """
    binary = _resolve_secret_tool()
    limit = _TIMEOUT if timeout is None else timeout
    try:
        result = spawn.run(
            [binary, "lookup", "service", service, "username", account],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=limit,
        )
    except subprocess.TimeoutExpired as e:
        raise SecretServiceTimeout(
            f"secret-tool lookup timed out after {limit}s"
        ) from e
    if result.returncode == 0:
        return result.stdout
    if result.returncode == 1 and not result.stdout and not result.stderr.strip():
        return None
    raise SecretServiceError(
        f"secret-tool lookup failed (rc={result.returncode}): "
        f"{result.stderr.strip()}"
    )


def set_password(
    service: str,
    account: str,
    password: str,
    *,
    label: str | None = None,
    timeout: float | None = None,
) -> None:
    """Create or update a Secret Service item via stdin."""
    binary = _resolve_secret_tool()
    limit = _TIMEOUT if timeout is None else timeout
    item_label = label or f"Password for '{account}' on '{service}'"
    try:
        result = spawn.run(
            [
                binary,
                "store",
                f"--label={item_label}",
                "service",
                service,
                "username",
                account,
            ],
            input=password,
            capture_output=True,
            text=True,
            timeout=limit,
        )
    except subprocess.TimeoutExpired as e:
        raise SecretServiceTimeout(
            f"secret-tool store timed out after {limit}s"
        ) from e
    if result.returncode != 0:
        raise SecretServiceError(
            f"secret-tool store failed (rc={result.returncode}): "
            f"{result.stderr.strip()}"
        )


def delete_password(
    service: str, account: str, timeout: float | None = None
) -> None:
    """Delete any matching Secret Service item."""
    binary = _resolve_secret_tool()
    limit = _TIMEOUT if timeout is None else timeout
    try:
        result = spawn.run(
            [binary, "clear", "service", service, "username", account],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=limit,
        )
    except subprocess.TimeoutExpired as e:
        raise SecretServiceTimeout(
            f"secret-tool clear timed out after {limit}s"
        ) from e
    if result.returncode != 0:
        raise SecretServiceError(
            f"secret-tool clear failed (rc={result.returncode}): "
            f"{result.stderr.strip()}"
        )
