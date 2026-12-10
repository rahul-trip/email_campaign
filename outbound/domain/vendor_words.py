"""What a customer reads when an outside service failed: the job, never the vendor or the request.

The stored text keeps the detail (``hunter: GET /email-finder: 429``) for staff and the logs; it
is shaped on read (``runner/failures.py::customer_error``), so rows written earlier are covered.
"""

from __future__ import annotations

import re
from typing import Any

from outbound.domain.vendors import VENDORS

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
    "mojeek",
    "gleif",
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


_OPERATOR = re.compile(r"(?<!\S)(?:-?(?:site|inurl|intitle|filetype):\S+|OR|AND|-\w+)(?!\S)")
_ENUM = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")


def plain_call(provider: str, operation: str, asked: str, got: str) -> tuple[str, str]:
    """What a stored call asked and got, for a customer: no model, vendor, query syntax or code.

    The stored row keeps the detail for staff; this shapes it on read, so older rows are
    covered too."""
    broke = bool(_VENDOR.search(got) or _REQUEST.search(got))
    if operation == "complete" or provider in LLM_CODES:
        failed = broke or got == "failed"
        return ("Reading and writing with AI" if asked else ""), (
            "The AI service did not answer" if failed else ""
        )
    if operation == "search" and asked:
        bare = re.sub(r'["()]', "", asked)
        words = " ".join(_OPERATOR.sub(" ", bare).split()).replace(" ,", ",")
        where = "LinkedIn" if "site:linkedin" in asked else "the web"
        asked = f"A search of {where}: {words}" if words else f"A search of {where}"
    elif provider == "job_boards" and asked:
        asked = "Their jobs board"
    if broke:
        got = without_vendors(got)
    else:
        got = re.sub(r"^(\w+) \([\w .:-]+\)$", r"\1", got)  # a checker's own raw status
        got = _ENUM.sub(lambda m: m.group(0).replace("_", " "), got)
    return asked, got


# The critic cites the lists it was shown ("[P11]", "S2's") and talks about "the sender".
_REFS = re.compile(r"\s*[(\[]\s*[PSHN]\d{1,3}(?:\s*(?:,|and|&|-|/)\s*[PSHN]?\d{1,3})*\s*[)\]]")
_OWNED_REF = re.compile(r"\b[PSHN]\d{1,3}(?:'|\u2019)s")
_BARE_REF = re.compile(r"\b[PSHN]\d{1,3}\b")
_SENDER = (
    (r"\babout (?:the )?sender\b", "about yourself"),
    (r"\b(?:the )?sender(?:'|\u2019)s", "your"),
    (r"\b(?:the )?sender (?:is|was)\b", "you are"),
    (r"\b(?:the )?sender has\b", "you have"),
    (r"\b(?:the )?sender does\b", "you do"),
    (r"\bthe sender\b", "you"),
)
_NOTE_SIZE = 180


def plain_note(text: str) -> str:
    """A checker's reason for a customer: short, "your", and no internal list ids."""
    out = _REFS.sub("", text)
    out = _OWNED_REF.sub("the", out)
    out = _BARE_REF.sub("that item", out)
    for pattern, words in _SENDER:
        out = re.sub(pattern, words, out, flags=re.IGNORECASE)
    out = " ".join(out.split())
    if len(out) > _NOTE_SIZE:  # whole sentences while they fit, so the advice is not lost
        kept = ""
        for sentence in re.split(r"(?<=[.!?]) (?=[A-Z])", out):
            if kept and len(kept) + 1 + len(sentence) > _NOTE_SIZE:
                break
            kept = f"{kept} {sentence}".strip()
        out = kept
    if len(out) > _NOTE_SIZE:
        out = out[:_NOTE_SIZE].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return out[:1].upper() + out[1:]


def plain_report(report: dict[str, Any] | None) -> dict[str, Any] | None:
    """A draft's lint report with each reason made plain (``plain_note``)."""
    if not report or not report.get("issues"):
        return report
    issues = [{**i, "message": plain_note(str(i.get("message") or ""))} for i in report["issues"]]
    return {**report, "issues": issues}


# ----------------------------------------------------------------- never name a vendor or source

_NAMES = sorted(
    {v.name for v in VENDORS if v.code != "llm"}
    | {"Y Combinator", "Tech.eu", "Hacker News", "DeepInfra", "OpenRouter", "GLEIF", "Mojeek"},
    key=len,
    reverse=True,
)
_NAMED = re.compile(r"(?<![\w.])(?:" + "|".join(re.escape(n) for n in _NAMES) + r")(?![\w])")
_CODED = re.compile(
    r"(?<![\w.-])(?:"
    + "|".join(sorted({*_JOBS, "directory", "articles"} - {"llm", "github"}, key=len, reverse=True))
    + r")(?![\w-])"
)
_DIRECTORY = re.compile(
    r"\b(?:the |our |a )?(?:shared |verified lead |Y Combinator |Tech\.eu )?directory\b",
    re.IGNORECASE,
)
_VENDOR_KEYS = frozenset({"provider", "vendor", "found_by", "verified_by"})


def neutral_words(text: str) -> str:
    """``text`` with every vendor, discovery source and the shared directory named in general
    words (ADR 0057). A last net for texts written before a rule; new texts avoid the names."""
    out = _DIRECTORY.sub("our records", text)
    out = _NAMED.sub("a service we use", out)
    return _CODED.sub("a service we use", out)


def neutral_event_data(data: dict[str, Any]) -> dict[str, Any]:
    """An event's data for a customer: no vendor keys, and no vendor or source in any text."""
    out: dict[str, Any] = {}
    for key, value in data.items():
        if key in _VENDOR_KEYS:
            continue
        if isinstance(value, str):
            value = neutral_words(value)
        elif isinstance(value, dict):
            value = neutral_event_data(value)
        elif isinstance(value, list):
            value = [neutral_words(v) if isinstance(v, str) else v for v in value]
        out[key] = value
    return out


# ----------------------------------------------- research text: where a fact was found, in words

_HN = r"(?:Hacker\s+News|HN)"
_WHO = r"(?:[\"'\u201c\u2018]?Who(?:'s|\u2019s| is) hiring\??[\"'\u201d\u2019]?)"
_HN_POST = re.compile(
    rf"\b(the|a|an|that|this)\s+{_HN}(?:\s+{_WHO})?\s+(?:post|thread|listing|posting|comment|ad)(s?)\b",
    re.IGNORECASE,
)
_HN_WHO = re.compile(rf"\b{_HN}\s+{_WHO}(?:\s+(?:post|thread|listing|posting)s?)?", re.IGNORECASE)
_HN_PLACE = re.compile(rf"\b(?:on|in|from|via|at|through)\s+{_HN}\b", re.IGNORECASE)
_HN_BARE = re.compile(rf"\b{_HN}\b(?!\w)")
_YC = re.compile(
    r"\b(?:Y\s?Combinator(?:'s|\u2019s)?|YC)\s+(?:directory|job\s+board|jobs\s+board|listing)s?\b"
    r"|\bWork\s+at\s+a\s+Startup\b",
    re.IGNORECASE,
)


def source_words(text: str) -> str:
    """Research prose with the site a fact was found on said in general words.

    "the Hacker News post lists roles" becomes "the public job post lists roles". Only the
    discovery and job-listing sources are rewritten (ADR 0057); other text is left alone."""
    if "http" in text or not text:
        return text
    out = _HN_POST.sub(lambda m: f"{m[1]} public job post{m[2]}", text)
    out = _HN_WHO.sub("a public job post", out)
    out = _HN_PLACE.sub("in a public listing", out)
    out = _HN_BARE.sub("a public listing", out)
    return _YC.sub("a public listing", out)


def source_words_in(value: Any) -> Any:
    """``source_words`` over every string inside a research dict or list (links are kept)."""
    if isinstance(value, str):
        return source_words(value)
    if isinstance(value, list):
        return [source_words_in(v) for v in value]
    if isinstance(value, dict):
        return {k: source_words_in(v) for k, v in value.items()}
    return value
