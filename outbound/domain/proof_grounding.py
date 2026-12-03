"""Checks, in code, that what a proof page says is something a source says (no I/O).

A model proposes figures, a metric, a record and a match line; none of it reaches the page unless
the words it rests on are in a text the person or the research really holds:

- a value and its label are checked together against ONE sentence of a text: every number
  exact, every content word of the label present, so a count never moves to another scope;
- a technology is shared only when the research names it and the person's profile or own sources
  name it too (whole words, case-insensitive; a name of up to three letters must match its case,
  so "Go" is not the word "go");
- the profile wins: where it states the same thing with another number, the source's is dropped;
- an address a person types on their own page has its own strict check (``own_link``).
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

_TOKEN = re.compile(r"[a-z0-9][a-z0-9+#.'-]*", re.I)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*[kKmM%]?")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")
_STOP = frozenset(
    [
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "over",
        "than",
        "then",
        "them",
        "they",
        "their",
        "our",
        "your",
        "are",
        "was",
        "were",
        "has",
        "have",
        "had",
        "not",
        "but",
        "all",
        "any",
        "can",
        "per",
        "via",
        "its",
        "out",
        "off",
        "one",
        "two",
        "use",
        "used",
        "using",
        "also",
        "more",
        "most",
    ]
)


def stem(word: str) -> str:
    w = word.lower().strip(".'-")
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def words(text: str, *, minimum: int = 3) -> set[str]:
    """The content words of ``text``: lower case, plural s cut, short and joining words left out."""
    return {
        s
        for t in _TOKEN.findall(text or "")
        if len(s := stem(t)) >= minimum and s not in _STOP and not s.isdigit()
    }


def numbers(text: str) -> set[str]:
    """The numbers in ``text`` as written, commas dropped ("10,000" is "10000", "10k" is "10k")."""
    return {m.replace(",", "").lower() for m in _NUMBER.findall(text or "")}


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text or "") if s.strip()]


_CLAUSE = re.compile(r";|\b(?:and|while|but|whereas)\b", re.I)


def units_of(texts: Iterable[str]) -> list[str]:
    """What a pair is checked against: each sentence of the texts and each clause of a sentence,
    never a whole paragraph, so a number is read only with the words next to it."""
    found: list[str] = []
    for text in texts:
        for sentence in sentences(str(text or "")):
            clauses = [c.strip() for c in _CLAUSE.split(sentence) if c.strip()]
            found.extend(clauses if len(clauses) > 1 else [sentence])
    return found


def pair_in(value: str, label: str, units: Sequence[str]) -> bool:
    """Whether one unit has every number of ``value`` (exact) and every content word of
    ``label``. A value with no digit is never grounded."""
    need = numbers(value)
    scope = words(label)
    if not need or not scope:
        return False
    return any(need <= numbers(u) and scope <= words(u) for u in units)


def conflicts(value: str, label: str, profile_units: Sequence[str]) -> bool:
    """The confirmed profile states the same scope with other numbers: the profile wins, so a
    source's number for it is not shown."""
    need, scope = numbers(value), words(label)
    same = [u for u in profile_units if scope and scope <= words(u) and numbers(u)]
    return bool(same) and not any(need <= numbers(u) for u in same)


def numbers_ok(text: str, evidence: str) -> bool:
    """Every number in ``text`` is in ``evidence``."""
    return numbers(text) <= numbers(evidence)


# ------------------------------------------------------------------ technology


def _terms(value: object) -> list[str]:
    if isinstance(value, str):
        value = re.split(r"[;,\n]", value)
    if not isinstance(value, Iterable):
        return []
    return [str(v).strip() for v in value if str(v).strip()]


def _named(tech: str, text: str) -> bool:
    exact = len(tech) <= 3 and tech.isalpha()
    pattern = rf"(?<![\w+#.]){re.escape(tech)}(?![\w+#]|\.\w)"
    return bool(re.search(pattern, text, 0 if exact else re.I))


def shared_tech(
    profile: Mapping[str, Any], own_texts: Iterable[str], research_tech: object, limit: int = 6
) -> tuple[str, ...]:
    """The research's technologies that the person names too, in the research's order and
    spelling. The person names one in their confirmed profile (an item of ``technologies``) or in
    the text of their own sources (a website, a résumé, a repository's language or description)."""
    mine = {t.lower() for t in _terms(profile.get("technologies"))}
    text = "\n".join(str(t or "") for t in own_texts)
    found: list[str] = []
    for tech in _terms(research_tech):
        if len(tech) > 30 or tech.lower() in {f.lower() for f in found}:
            continue
        if tech.lower() in mine or (text and _named(tech, text)):
            found.append(tech)
        if len(found) >= limit:
            break
    return tuple(found)


# ------------------------------------------------------------------ small texts from the profile


def terms_of_roles(value: object) -> list[str]:
    return _terms(value)


_DANGLING = r"(?:\s+(?:and|or|to|for|of|in|on|at|with|a|an|the|who|that|by|from))+$"


def clean_cut(text: str, limit: int) -> str:
    """``text`` cut to ``limit``: the whole sentences that fit, else the words that fit; never
    mid-word, with no dangling joiner."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text.rstrip(" ,;:-")
    kept = ""
    for sentence in sentences(text):
        if len(f"{kept} {sentence}".strip()) > limit:
            break
        kept = f"{kept} {sentence}".strip()
    if kept:
        return kept
    cut = text[:limit]
    if text[limit : limit + 1] not in ("", " "):
        cut = cut.rsplit(" ", 1)[0] if " " in cut else ""
    cut = re.sub(
        r"(?:\s+(?:and|or|to|for|of|in|on|at|with|a|an|the|who|that|by|from))+$",
        "",
        cut,
        flags=re.I,
    )
    return cut.rstrip(" ,;:-.")


# ------------------------------------------------------------------ an address a person types

_HOST = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,24}|xn--[a-z0-9-]{2,40})$"
)
_PRIVATE_TLDS = frozenset(
    [
        "localhost",
        "local",
        "internal",
        "lan",
        "home",
        "corp",
        "intranet",
        "test",
        "invalid",
        "onion",
        "arpa",
    ]
)
MAX_OWN_URL = 300


def real_host(url: str) -> str:
    """The host of an address as it reads: lower case, no ``www.``."""
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def own_link(value: object) -> str | None:
    """The address, or None, when it is one a person may put on their own page: https, a public
    host name (no address of a machine, no ``localhost``), no user or password, no unusual port,
    on one line, within the length cap. The page shows it as its real host."""
    url = str(value or "").strip()
    if not url or len(url) > MAX_OWN_URL or re.search(r"[\s\x00-\x1f\x7f\\]", url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if (
        parts.scheme != "https"
        or not host
        or parts.username
        or parts.password
        or "@" in parts.netloc
    ):
        return None
    if port not in (None, 443) or len(host) > 253:
        return None
    try:
        ipaddress.ip_address(host.strip("[]"))
        return None  # a machine's address
    except ValueError:
        pass
    if not _HOST.match(host) or host.rsplit(".", 1)[-1] in _PRIVATE_TLDS:
        return None
    return url.split("#", 1)[0]


def relevant_parts(text: str, terms: set[str], limit: int) -> str:
    """The sentences of ``text`` that share the most with ``terms`` (or carry a number), in their
    own order, up to ``limit`` characters: what a model is sent of a long text."""
    parts = sentences(" ".join(str(text or "").split()))
    scored = sorted(
        range(len(parts)),
        key=lambda i: (-(len(words(parts[i]) & terms) * 2 + bool(numbers(parts[i]))), i),
    )
    keep: set[int] = set()
    used = 0
    for i in scored:
        if used + len(parts[i]) + 1 > limit:
            continue
        keep.add(i)
        used += len(parts[i]) + 1
    return " ".join(parts[i] for i in sorted(keep))
