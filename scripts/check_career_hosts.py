"""Check the link-only career hosts list by hand: does each employer's website still resolve?

Reads ``outbound/providers/data/career_hosts.json`` and looks up each EMPLOYER's website in DNS.
The job site itself is never asked: not a page, not an API, not even its name.

    uv run python -m scripts.check_career_hosts

Never run by the tests or the worker.
"""

from __future__ import annotations

import socket
import sys
from collections.abc import Callable
from pathlib import Path

from outbound.providers.adapters.role_search import CAREER_HOSTS_FILE, career_hosts


def _resolves(host: str) -> bool:
    try:
        return bool(socket.getaddrinfo(host, 443))
    except OSError:
        return False


def check(
    path: Path = CAREER_HOSTS_FILE,
    *,
    resolves: Callable[[str], bool] = _resolves,
    out: Callable[[str], None] = print,
) -> list[str]:
    """Check every row; returns the websites that do not resolve."""
    gone: list[str] = []
    for host, employer in career_hosts(path).items():
        ok = resolves(employer.website) or resolves(f"www.{employer.website}")
        if not ok:
            gone.append(employer.website)
        out(f"{employer.name}\t{employer.website}\t{'ok' if ok else 'no DNS'}\t{host}")
    return gone


def main() -> int:
    return 1 if check() else 0


if __name__ == "__main__":
    sys.exit(main())
