"""Run in a Rex login terminal on the receiving machine."""
import sys

from ccswap import providers
from ccswap.peer import identities, peer, resolve


def receive(provider, digest, mode):
    if not peer() or mode not in ("check", "apply"):
        raise ValueError("Peer switching disabled or unknown mode")
    number = resolve(identities(provider), digest)
    if mode == "apply":
        providers.get(provider).factory().switch_to(number, json_output=True)


if __name__ == "__main__":
    try:
        receive(*sys.argv[1:])
    except Exception:
        sys.exit("Peer account unavailable or switch failed")
