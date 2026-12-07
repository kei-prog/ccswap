"""Unit tests for the Linux ``secret-tool`` CLI wrapper (ccswap.linux_secret_service)."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from ccswap import linux_secret_service

pytestmark = pytest.mark.no_keychain_fake


def _completed(returncode: int, stdout: str = "", stderr: str = ""):
    return subprocess.CompletedProcess(
        args=["secret-tool"], returncode=returncode, stdout=stdout, stderr=stderr
    )


def _patch_binary():
    return patch(
        "ccswap.linux_secret_service._resolve_secret_tool",
        return_value="/usr/bin/secret-tool",
    )


def test_get_password_returns_exact_stdout_on_rc0():
    with _patch_binary(), patch("ccswap.linux_secret_service.spawn.run") as run:
        run.return_value = _completed(0, stdout='{"token":"secret"}')
        assert linux_secret_service.get_password("gemini", "antigravity") == '{"token":"secret"}'
        args = run.call_args.args[0]
        assert args == ["/usr/bin/secret-tool", "lookup", "service", "gemini", "username", "antigravity"]
        assert run.call_args.kwargs["stdin"] is subprocess.DEVNULL
        assert run.call_args.kwargs["timeout"] == linux_secret_service._TIMEOUT


def test_get_password_returns_none_when_not_found():
    with _patch_binary(), patch("ccswap.linux_secret_service.spawn.run") as run:
        run.return_value = _completed(1, stdout="", stderr="")
        assert linux_secret_service.get_password("gemini", "antigravity") is None


def test_get_password_raises_on_dbus_or_locked_error():
    with _patch_binary(), patch("ccswap.linux_secret_service.spawn.run") as run:
        run.return_value = _completed(1, stderr="secret-tool: Cannot autolaunch D-Bus")
        with pytest.raises(linux_secret_service.SecretServiceError):
            linux_secret_service.get_password("gemini", "antigravity")


def test_get_password_raises_on_timeout():
    expired = subprocess.TimeoutExpired(cmd="secret-tool", timeout=5.0)
    with _patch_binary(), patch("ccswap.linux_secret_service.spawn.run", side_effect=expired):
        with pytest.raises(linux_secret_service.SecretServiceTimeout):
            linux_secret_service.get_password("gemini", "antigravity")


def test_set_password_writes_secret_via_stdin_never_argv():
    with _patch_binary(), patch("ccswap.linux_secret_service.spawn.run") as run:
        run.return_value = _completed(0)
        linux_secret_service.set_password("gemini", "antigravity", "super-secret-json")
        args = run.call_args.args[0]
        kwargs = run.call_args.kwargs
        assert args == [
            "/usr/bin/secret-tool",
            "store",
            "--label=Password for 'antigravity' on 'gemini'",
            "service",
            "gemini",
            "username",
            "antigravity",
        ]
        assert "super-secret-json" not in args
        assert kwargs["input"] == "super-secret-json"


def test_set_password_raises_on_nonzero_exit():
    with _patch_binary(), patch("ccswap.linux_secret_service.spawn.run") as run:
        run.return_value = _completed(1, stderr="secret-tool: Failed to unlock collection")
        with pytest.raises(linux_secret_service.SecretServiceError):
            linux_secret_service.set_password("gemini", "antigravity", "secret")


def test_delete_password_calls_clear():
    with _patch_binary(), patch("ccswap.linux_secret_service.spawn.run") as run:
        run.return_value = _completed(0)
        linux_secret_service.delete_password("gemini", "antigravity")
        args = run.call_args.args[0]
        assert args == ["/usr/bin/secret-tool", "clear", "service", "gemini", "username", "antigravity"]


def test_missing_secret_tool_raises_secret_service_error():
    with (
        patch("ccswap.linux_secret_service.os.path.isfile", return_value=False),
        patch("ccswap.linux_secret_service.shutil.which", return_value=None),
    ):
        with pytest.raises(linux_secret_service.SecretServiceError, match="not installed"):
            linux_secret_service.get_password("gemini", "antigravity")
