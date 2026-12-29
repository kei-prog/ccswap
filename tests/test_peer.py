import json
import subprocess
from unittest.mock import Mock

import pytest

from ccswap import peer, peer_receive


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(peer.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(peer, "get_backup_root", lambda: tmp_path)
    config = tmp_path / ".config/ccswap/peer"
    config.parent.mkdir(parents=True)
    config.write_text("Laptop")
    return tmp_path


@pytest.mark.parametrize("provider,scope", [
    ("claude", "organizationUuid"), ("codex", "accountId"), ("agy", None)
])
def test_manual_roundtrip(setup, monkeypatch, provider, scope):
    path = setup / peer.ROSTERS[provider]
    path.parent.mkdir(exist_ok=True)
    account = {"email": "person@example.org"}
    accounts = {"1": account}
    if scope:
        account[scope] = "first"
        accounts["2"] = {**account, scope: "second"}
    path.write_text(json.dumps({"accounts": accounts}))
    send = Mock()
    monkeypatch.setattr(peer, "send", send)
    result = {"switched": True, "to": {"number": 1}}
    peer.manual_switch(provider, lambda: result)
    host, kind, digest = send.call_args.args
    assert (host, kind) == ("Laptop", provider)
    assert "person" not in digest
    path.write_text(json.dumps({"accounts": {"7": account}}))
    switcher = Mock()
    monkeypatch.setattr(peer_receive.providers, "get", lambda _: Mock(factory=lambda: switcher))
    peer_receive.receive(provider, digest, "check")
    switcher.switch_to.assert_not_called()
    peer_receive.receive(provider, digest, "apply")
    switcher.switch_to.assert_called_once_with("7", json_output=True)
    send.assert_called_once()


def test_missing_or_duplicate():
    for ids in ({}, {"1": "same", "2": "same"}):
        with pytest.raises(ValueError):
            peer.resolve(ids, "same")


def test_send_uses_ssh_with_stdin_script(monkeypatch):
    digest = "a" * 64
    run = Mock()
    monkeypatch.setattr(peer.subprocess, "run", run)
    peer.send("mac-herdr", "agy", digest, check_only=True)
    cmd = run.call_args.args[0]
    assert cmd[0] == "ssh"
    assert cmd[-8:] == ["--", "mac-herdr", "sh", "-s", "--", "agy", digest, "check"]
    assert run.call_args.kwargs["input"] == peer.REMOTE_SCRIPT
    assert run.call_args.kwargs["text"] is True
    assert run.call_args.kwargs["check"] is True


@pytest.mark.parametrize("host,provider,digest,check_only", [
    ("-bad", "agy", "a" * 64, False),
    ("mac herdr", "agy", "a" * 64, False),
    ("mac-herdr", "unknown", "a" * 64, False),
    ("mac-herdr", "agy", "not-a-digest", False),
    ("mac-herdr", "agy", "A" * 64, False),
])
def test_send_rejects_invalid_inputs(monkeypatch, host, provider, digest, check_only):
    run = Mock()
    monkeypatch.setattr(peer.subprocess, "run", run)
    with pytest.raises(ValueError):
        peer.send(host, provider, digest, check_only=check_only)
    run.assert_not_called()


def test_unreachable_keeps_switch(setup, monkeypatch):
    monkeypatch.setattr(peer, "identities", lambda _: {"1": "id"})
    send = Mock(side_effect=subprocess.TimeoutExpired("ssh", 5))
    monkeypatch.setattr(peer, "send", send)
    warn = Mock()
    peer.manual_switch("agy", lambda: {"switched": False})
    send.assert_not_called()
    result = peer.manual_switch("agy", lambda: {"switched": True, "to": {"number": 1}}, warn=warn)
    assert result["switched"] and peer.WARNING in result["note"]
    warn.assert_called_once()
    assert not peer.manual_result.get()
