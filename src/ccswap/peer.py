"""Opt-in, one-hop mirroring of explicit account switches over Rex."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from contextvars import ContextVar
from pathlib import Path

from ccswap.paths import get_backup_root

manual_result = ContextVar("manual_result", default=False)
ROSTERS = {"claude": "sequence.json", "codex": "codex/sequence.json", "agy": "agy/accounts.json"}
WARNING = "Local switch succeeded. Peer switch unconfirmed. Check the other device."


def peer():
    try:
        host = (Path.home() / ".config/ccswap/peer").read_text().strip()
    except FileNotFoundError:
        return None
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", host):
        raise ValueError("Invalid Rex host label")
    return host


def identities(provider):
    data = json.loads((get_backup_root() / ROSTERS[provider]).read_text())
    ids = {}
    for number, record in data["accounts"].items():
        email = record.get("email")
        if not email or "@" not in email:
            continue
        scope = {"claude": "organizationUuid", "codex": "accountId"}.get(provider)
        key = [provider, email.casefold(), record.get(scope) or ""]
        ids[number] = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    return ids


def resolve(ids, digest):
    (number,) = [slot for slot, value in ids.items() if value == digest]
    return number


def send(host, provider, digest, *, check_only=False):
    rex = ["rex", "-S", host, "--timeout", "4s"]
    listing = subprocess.run(
        [*rex, "session", "list", "--json"], capture_output=True, timeout=6, check=True
    )
    session = json.loads(listing.stdout)["sessions"][0]["session_id"]
    subprocess.run(
        [*rex, "run", "-s", session, "--focus=false", "--wait", "--",
         "sh", "-c", 'exec "$HOME/.local/share/uv/tools/ccswap/bin/python" -I -m ccswap.peer_receive "$@"',
         "ccswap-peer", provider, digest, "check" if check_only else "apply"],
        capture_output=True, timeout=25, check=True,
    )


def manual_switch(provider, action, *args, warn=None, **kwargs):
    """Only interactive entry points call this. Auto and received switches bypass it."""
    token = manual_result.set(True)
    try:
        result = action(*args, **kwargs)
    finally:
        manual_result.reset(token)
    if not isinstance(result, dict) or not result.get("switched"):
        return result
    try:
        host = peer()
        if host:
            ids = identities(provider)
            digest = ids[str(result["to"]["number"])]
            resolve(ids, digest)
            send(host, provider, digest)
    except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError):
        if warn:
            warn(WARNING)
        else:
            print(WARNING, file=sys.stderr)
        result["note"] = f'{result.get("note") or ""}\n{WARNING}'.strip()
    return result
