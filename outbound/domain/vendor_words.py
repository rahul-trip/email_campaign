"""What a customer reads when an outside service failed: the job, never the vendor or the request.

The stored text keeps the detail (``hunter: GET /email-finder: 429``) for staff and the logs; it
is shaped on read (``runner/failures.py::customer_error``), so rows written earlier are covered.
"""

from __future__ import annotations

import re

LLM_CODES = (
    "anthropic",
    "openai",
    "gemini",
    "ollama",
    "github_copilot",
    "openai_compatible",
    "llm",
)
FINDER_CODES = ("hunter", "icypeas", "anymailfinder", "generect", "prospeo", "zerobounce")
CHECKER_CODES = (
    "myemailverifier",
    "orbisearch",
    "millionverifier",
    "bounceban",
    "scrubby",
    "enrichley",
)
MAILBOX_CODES = ("gmail", "graph", "imap", "smtp")
SEARCH_CODES = (
    "tavily",
    "exa",
    "companies_house",
    "yc_directory",
    "techeu",
    "role_search",
    "hn_hiring",
    "hiring_boards",
    "job_boards",
    "github",
    "client_metadata",
)

_JOBS: dict[str, str] = {
    **dict.fromkeys(FINDER_CODES, "We could not look up an address just now"),
    **dict.fromkeys(CHECKER_CODES, "We could not check an address just now"),
    **dict.fromkeys(SEARCH_CODES, "We could not search the web just now"),
    **dict.fromkeys(LLM_CODES, "The AI service did not answer just now"),
    **dict.fromkeys(MAILBOX_CODES, "We could not reach your mailbox just now"),
}
_OTHER = "A service we use did not answer just now"
_CODES = "|".join(sorted(_JOBS, key=len, reverse=True))
_VENDOR = re.compile(rf"(?<![\w.-])({_CODES}): ")
_REQUEST = re.compile(r"\b(?:GET|POST|PUT|PATCH|DELETE) (?:/|https?:)")
_LIMIT = re.compile(r"limit|out of credit|budget", re.IGNORECASE)
_RESETS = re.compile(r"\(resets \d{4}-\d{2}-\d{2}\)")


def _without_vendor_asides(text: str) -> str:
    """``text`` less every bracketed part that quotes a vendor or a request."""
    out: list[str] = []
    depth = start = kept = 0
    for at, char in enumerate(text):
        if char == "(":
            if depth == 0:
                start = at
            depth += 1
        elif char == ")" and depth:
            depth -= 1
            if depth == 0:
                aside = text[start : at + 1]
                if _VENDOR.search(aside) or _REQUEST.search(aside):
                    out.append(text[kept:start].rstrip())
                    kept = at + 1
    out.append(text[kept:])
    return "".join(out)


def without_vendors(text: str) -> str:
    """A stored failure text with no vendor name, request or status code in it."""
    shorter = _without_vendor_asides(text)
    named = _VENDOR.search(shorter)
    if not (named or _REQUEST.search(shorter)):
        return shorter
    if shorter.startswith("ReconnectNeeded: "):
        return "Your mailbox needs to be connected again, under Settings."
    line = _JOBS[named.group(1)] if named else _OTHER
    if _LIMIT.search(shorter):
        resets = _RESETS.search(shorter)
        when = f" {resets.group(0)}" if resets else ""
        return f"{line}: a usage limit was reached. We'll try again.{when}"
    return f"{line}. We'll try again."
