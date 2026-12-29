"""Opt-in, one-hop mirroring of explicit account switches over SSH."""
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
MODES = ("check", "apply")
HOST_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
DIGEST_RE = re.compile(r"[0-9a-f]{64}")
WARNING = "Local switch succeeded. Peer switch unconfirmed. Check the other device."

# Passed via stdin to `sh -s -- <provider> <digest> <mode>` so the remote login
# shell never re-parses the script or interpolates arguments.
# On macOS, SSH sessions cannot read/write login.keychain-db (rc=36), so run
# peer_receive inside the user's Aqua GUI domain via a temporary launchctl job.
# On Linux, drop SSH_* env vars so ccswap uses Secret Service instead of file fallback.
REMOTE_SCRIPT = """\
set -eu
provider="$1"
digest="$2"
mode="$3"
py="$HOME/.local/share/uv/tools/ccswap/bin/python"
if [ "$(uname -s)" = "Darwin" ]; then
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/ccswap-peer.XXXXXX")
  chmod 700 "$tmp"
  label="com.kei.ccswap-peer.$$.$(date +%s)"
  cleanup() {
    launchctl remove "$label" >/dev/null 2>&1 || true
    rm -rf "$tmp"
  }
  trap cleanup EXIT INT TERM
  cat >"$tmp/run.sh" <<'EOF'
#!/bin/sh
py="$1"
provider="$2"
digest="$3"
mode="$4"
tmp="$5"
"$py" -I -m ccswap.peer_receive "$provider" "$digest" "$mode" >"$tmp/out" 2>"$tmp/err"
rc=$?
printf '%s\\n' "$rc" >"$tmp/rc.tmp"
mv "$tmp/rc.tmp" "$tmp/rc"
exit "$rc"
EOF
  chmod 700 "$tmp/run.sh"
  launchctl submit -l "$label" -- /bin/sh "$tmp/run.sh" "$py" "$provider" "$digest" "$mode" "$tmp"
  i=0
  while [ ! -f "$tmp/rc" ] && [ "$i" -lt 250 ]; do
    sleep 0.1
    i=$((i + 1))
  done
  if [ ! -f "$tmp/rc" ]; then
    echo "Peer receive timed out" >&2
    exit 1
  fi
  [ -s "$tmp/out" ] && cat "$tmp/out"
  [ -s "$tmp/err" ] && cat "$tmp/err" >&2
  exit "$(cat "$tmp/rc")"
fi
unset SSH_TTY SSH_CLIENT SSH_CONNECTION
if [ -z "${XDG_RUNTIME_DIR:-}" ] && [ -d "/run/user/$(id -u)" ]; then
  export XDG_RUNTIME_DIR="/run/user/$(id -u)"
fi
if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ] && [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -S "${XDG_RUNTIME_DIR}/bus" ]; then
  export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR}/bus"
fi
exec "$py" -I -m ccswap.peer_receive "$provider" "$digest" "$mode"
"""


def peer():
    try:
        host = (Path.home() / ".config/ccswap/peer").read_text().strip()
    except FileNotFoundError:
        return None
    if not HOST_RE.fullmatch(host):
        raise ValueError("Invalid SSH host label")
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


def _validate_target(host, provider, digest, mode):
    if not isinstance(host, str) or not HOST_RE.fullmatch(host):
        raise ValueError("Invalid SSH host label")
    if provider not in ROSTERS:
        raise ValueError("Unknown provider")
    if not isinstance(digest, str) or not DIGEST_RE.fullmatch(digest):
        raise ValueError("Invalid account digest")
    if mode not in MODES:
        raise ValueError("Unknown mode")


def send(host, provider, digest, *, check_only=False):
    mode = "check" if check_only else "apply"
    _validate_target(host, provider, digest, mode)
    subprocess.run(
        [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=5",
            "-o", "ServerAliveInterval=5",
            "-o", "ServerAliveCountMax=2",
            "--",
            host,
            "sh", "-s", "--", provider, digest, mode,
        ],
        input=REMOTE_SCRIPT,
        text=True,
        capture_output=True,
        timeout=30,
        check=True,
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
