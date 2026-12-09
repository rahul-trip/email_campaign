"""Check the curated corporate-group list by hand: does each domain belong to a live company?

Reads ``outbound/providers/data/corporate_groups.json``. For each domain it asks DNS (A and MX)
and fetches the company's own home page once, with a timeout and a pause between domains. It
never touches a job site. A domain with neither an address nor a mail exchanger is "dead"; one
that resolves but whose page cannot be read is "unreachable" (many large sites refuse robots).
``--write`` moves dead domains from ``domains`` to ``unverified``, which is never proposed.

    uv run python -m scripts.check_corporate_groups
    uv run python -m scripts.check_corporate_groups --write

Never run by the tests or the worker.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

import dns.exception
import dns.resolver
import httpx

from outbound.providers.corporate_groups import DATA_FILE


def dns_status(domain: str) -> str:
    """``ok`` when the domain has an address or a mail exchanger, else ``dead``."""
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5.0
    for kind in ("A", "MX"):
        try:
            resolver.resolve(domain, kind)
            return "ok"
        except dns.exception.DNSException:
            continue
    return "dead"


def page_status(domain: str, client: httpx.Client) -> str:
    try:
        reply = client.get(f"https://{domain}/", follow_redirects=True, timeout=10.0)
    except httpx.HTTPError:
        return "unreachable"
    return "ok" if reply.status_code < 500 else f"http{reply.status_code}"


def check(
    path: Path = DATA_FILE,
    *,
    client: httpx.Client | None = None,
    write: bool = False,
    pause: float = 0.5,
    sleep: Callable[[float], None] = time.sleep,
    out: Callable[[str], None] = print,
    dns_check: Callable[[str], str] = dns_status,
) -> list[str]:
    """Check every domain; returns the dead ones. Rows keep their order."""
    data = json.loads(path.read_text(encoding="utf-8"))
    http = client or httpx.Client(headers={"User-Agent": "outbound-domain-check"})
    dead: list[str] = []
    first = True
    for group in data["groups"]:
        for domain in list(group["domains"]):
            if not first:
                sleep(pause)
            first = False
            dns_result = dns_check(domain)
            page = page_status(domain, http) if dns_result == "ok" else "-"
            out(f"{group['name']}\t{domain}\t{dns_result}\t{page}")
            if dns_result == "dead":
                dead.append(domain)
                if write:
                    group["domains"].remove(domain)
                    group.setdefault("unverified", []).append(domain)
    if write and dead:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out(f"moved {len(dead)} domains to unverified")
    return dead


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--write", action="store_true", help="move dead domains to unverified")
    check(write=parser.parse_args(argv).write)
    return 0


if __name__ == "__main__":
    sys.exit(main())
