# Mirror manual switches over SSH

For two trusted machines with ccswap installed by uv at the default tool
location, configure a passwordless SSH host alias on each side (for example in
`~/.ssh/config`). Put the other machine's SSH host alias alone in
`~/.config/ccswap/peer`. Restart any open dashboards. Remove the file on both
machines to disable. No polling, daemon, or automatic rotation.

On macOS receivers, SSH sessions cannot read or write `login.keychain-db`
(`rc=36`), so `send()` runs `ccswap.peer_receive` inside the user's Aqua
login domain via a temporary `launchctl submit` job and removes it afterward.
The Mac's `login.keychain-db` must be unlocked. On Linux receivers, `send()`
clears `SSH_TTY`, `SSH_CLIENT`, and `SSH_CONNECTION` (and fills
`XDG_RUNTIME_DIR` / `DBUS_SESSION_BUS_ADDRESS` when unset) so `ccswap` uses
Secret Service instead of the SSH file fallback.

The CLI, dashboard and menu bar mirror successful manual changes for Claude
Code, Codex and Antigravity. The receiving machine looks up an existing
account by a SHA-256 digest of provider, lowercased email and organization
or account ID where applicable. The digest is a stable identifier, not a
secret. No credentials, quota data or force options are copied. Different
slot numbers work. Missing and ambiguous matches fail closed.

Delivery is best effort. An offline peer, a failed switch or a timeout
leaves the local switch intact and shows a warning. Check the other device
before retrying. There is no offline queue or concurrent conflict resolution.
Already running clients may require restarting.
