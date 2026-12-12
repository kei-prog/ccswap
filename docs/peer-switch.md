# Mirror manual switches over Rex

For two trusted machines with ccswap installed by uv at the default tool
location, configure a Rex host label on each side. Put the other machine's
label alone in ~/.config/ccswap/peer. Restart any open dashboards.
Remove the file on both machines to disable. Rex must be on PATH and the
receiving Rex server needs an open session. No polling or automatic rotation.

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
