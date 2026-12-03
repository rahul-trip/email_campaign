"""Check the curated job-board list by hand: does each board still exist, and how many roles?

Reads ``outbound/providers/data/hiring_boards.json`` and asks each board's public feed once, one
request a second. Prints name, vendor, board, status, postings and engineering postings.
``--write`` rewrites the file without the rows whose board answered 404.

    uv run python -m scripts.check_hiring_boards
    uv run python -m scripts.check_hiring_boards --write

Never run by the tests or the worker.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from outbound.providers.adapters.hiring_boards import DATA_FILE, _wanted, load_boards
from outbound.providers.adapters.jobboards import JobBoards
from outbound.providers.errors import ProviderError


def check(
    path: Path = DATA_FILE,
    *,
    client: httpx.Client | None = None,
    write: bool = False,
    pause: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    out: Callable[[str], None] = print,
) -> list[str]:
    """Check every row; returns the names of the boards that answered 404."""
    boards = load_boards(path)
    reader = JobBoards(client=client)
    gone: list[str] = []
    for n, board in enumerate(boards):
        if n:
            sleep(pause)
        status, total, eng = "ok", 0, 0
        try:
            postings = reader.postings(board.ref)
            total = len(postings)
            eng = sum(_wanted(p.title, ()) for p in postings)
        except ProviderError as error:
            status = str(error.status_code or "error")
            if error.status_code == 404:
                gone.append(board.name)
        out(f"{board.name}\t{board.ref.vendor}\t{board.ref.name}\t{status}\t{total}\t{eng}")
    if write and gone:
        rows = json.loads(path.read_text())
        kept = [r for r in rows if r.get("name") not in gone]
        path.write_text(json.dumps(kept, indent=2, ensure_ascii=False) + "\n")
        out(f"removed {len(rows) - len(kept)} rows")
    return gone


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--write", action="store_true", help="drop rows whose board is gone (404)")
    check(write=parser.parse_args(argv).write)
    return 0


if __name__ == "__main__":
    sys.exit(main())
