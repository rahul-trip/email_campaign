"""Summarise production logs in a few lines: warnings and errors grouped, 4xx/5xx, slow requests.

Reads the JSON log lines on stdin, so the raw logs never reach a person or an agent
(docs/technical/quality/live-testing.md, "Read the logs cheaply"):

    ssh -i ~/.ssh/gcp_key2 jijianoagency@136.71.142.213 \\
        'docker logs --since 30m outbound-api-1 2>&1;
         docker logs --since 30m outbound-worker-1 2>&1' \\
        | python3 scripts/live_logs.py

Ids, URLs and numbers in a reason are folded to "#", so the same problem counts once.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from collections.abc import Iterable

SLOW_MS = 3000
QUIET_4XX = (401, 404)  # signed-out pages and missing logos: normal traffic
ID = re.compile(r"/[0-9a-f-]{20,}")
NOISE = re.compile(r"[0-9a-f-]{20,}|https?://\S+|\d+")


def summarise(lines: Iterable[str]) -> tuple[Counter[str], Counter[str]]:
    """What went wrong (grouped), and which routes were slow."""
    problems: Counter[str] = Counter()
    slow: Counter[str] = Counter()
    for line in lines:
        start = line.find("{")
        if start < 0:
            if re.search(r"Traceback|Error", line):
                problems["RAW " + line.strip()[:90]] += 1
            continue
        try:
            entry = json.loads(line[start:])
        except ValueError:
            continue
        event, level = entry.get("event", ""), entry.get("level", "")
        if event == "http_request":
            status = int(entry.get("status") or 0)
            path = ID.sub("/{id}", entry.get("path", ""))
            if status >= 500 or (status >= 400 and status not in QUIET_4XX):
                problems[f"HTTP {status} {entry.get('method')} {path}"] += 1
            if int(entry.get("duration_ms") or 0) > SLOW_MS and "/assets" not in path:
                slow[path] += 1
        elif level in ("warning", "error", "critical"):
            reason = str(entry.get("reason") or entry.get("error") or entry.get("kind") or "")
            problems[f"{level[:4]} {event}: {NOISE.sub('#', reason)[:70]}"] += 1
    return problems, slow


def main() -> None:
    problems, slow = summarise(sys.stdin)
    for key, n in problems.most_common(25):
        print(n, key)
    print(f"--slow>{SLOW_MS // 1000}s--")
    for key, n in slow.most_common(6):
        print(n, key)


if __name__ == "__main__":
    main()
