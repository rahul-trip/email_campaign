"""Small text helpers for people and company names. Pure functions, shared by every layer."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable


def split_person(cell: str) -> tuple[str, str]:
    """``"Jack Kelly\\n(Co-Founder)"`` becomes (name, title)."""
    lines = [line.strip() for line in cell.splitlines() if line.strip()]
    if not lines:
        return "", ""
    title = " ".join(lines[1:])
    match = re.fullmatch(r"\((.*)\)", title)
    return lines[0], (match.group(1).strip() if match else title)


def split_name(full_name: str) -> tuple[str | None, str | None]:
    """First name and the rest; either may be None."""
    parts = full_name.split()
    if not parts:
        return None, None
    return parts[0], " ".join(parts[1:]) or None


# Letters that accent-stripping leaves alone, as websites spell them ("Ørsted" is orsted.com).
_TRANSLITERATE = str.maketrans(
    {"ø": "o", "æ": "ae", "œ": "oe", "ß": "ss", "ł": "l", "đ": "d", "ð": "d", "þ": "th"}
)


def _plain(name: str) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", name.casefold().translate(_TRANSLITERATE))
    letters = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.findall(r"[^\W_]+", letters)


def same_person(a: str | None, b: str | None) -> bool:
    """Whether two names at one company are the same person.

    Case and accents are ignored, and a first name alone matches a full name that starts with
    it ("Romain" and "Romain Serres"), since that is how a person is often added first.
    """
    left, right = _plain(a or ""), _plain(b or "")
    if not left or not right:
        return False
    if left == right:
        return True
    shorter, longer = sorted((left, right), key=len)
    return len(shorter) == 1 and shorter[0] == longer[0]


# Words that say what kind of company it is rather than which one.
COMPANY_NOISE = frozenset(
    {"ltd", "limited", "llc", "inc", "incorporated", "gmbh", "plc", "co", "company", "corp",
     "corporation", "the", "group", "holdings", "sa", "bv", "ag", "llp", "and"}
)  # fmt: skip


def company_tokens(name: str) -> list[str]:
    """The words that identify a company: lower case, no accents, no Ltd, Inc, Group..."""
    return [t for t in _plain(name) if t not in COMPANY_NOISE]


def search_name(name: str) -> str:
    """A company's name as people write it in a profile: ``"Daxa inc"`` is ``"Daxa"``, ``"Acme
    Energy Ltd."`` is ``"Acme Energy"``. Empty when nothing but Ltd, Inc... is left."""
    kept = [w for w in name.split() if not set(_plain(w)) <= COMPANY_NOISE]
    return " ".join(kept).strip(" ,.")


def domain_label(domain: str) -> str:
    """``"tilt-energy.com"`` becomes ``"tiltenergy"``: the name part of a website."""
    return domain.lower().split(".")[0].replace("-", "")


def employer_matches(employer: str, company: str, domain: str) -> bool:
    """Whether a profile's employer is this company: all of its name, or its website's name.

    One shared word is never enough ("Grid", "Power" and "Energy" are in many names).
    """
    words = company_tokens(employer)
    if not words:
        return False
    wanted = company_tokens(company)
    if wanted and all(word in words for word in wanted):
        return True
    label = domain_label(domain)
    return len(label) >= 3 and (label in words or label == "".join(words))


def mentions_company(text: str, company: str, domain: str) -> bool:
    """Whether some text names the company (its whole name, or its website's name)."""
    words = _plain(text)
    wanted = company_tokens(company)
    if wanted and all(word in words for word in wanted):
        return True
    label = domain_label(domain)
    return len(label) >= 3 and label in words


def clean_person_name(name: str) -> str:
    """A name as a person would write it: no emoji, symbols or stray punctuation."""
    kept = "".join(ch if ch.isalpha() or ch in " -'." else " " for ch in name)
    return " ".join(kept.replace(" .", " ").split()).strip(" .-'")


def collapse_repeated_name(name: str) -> str:
    """``"Jane Doe Jane Doe"`` becomes ``"Jane Doe"``: a page or a profile heading that shows a
    name twice (a photo's caption and the heading) is one person, not two. Names of fewer than
    four words are left alone."""
    words = name.split()
    half = len(words) // 2
    if (
        len(words) >= 4
        and len(words) % 2 == 0
        and [w.casefold() for w in words[:half]] == [w.casefold() for w in words[half:]]
    ):
        return " ".join(words[:half])
    return name


def merges_another_name(name: str, others: Iterable[str]) -> bool:
    """Whether a name of four or more words holds, as whole consecutive words, the full name
    (two words or more) of one of ``others``, and is more than that name with one extra word.

    A search result's heading can run two people together ("Alan West Amit Abram" when
    "Amit Abram" is also found at the company). Nothing says which one it is, so the caller
    treats it as unconfirmed. One extra word ("Anna Maria Louise Doe" holding "Maria Louise
    Doe") is a middle or second name, not a merge."""
    words = [w.casefold() for w in name.split()]
    if len(words) < 4:
        return False
    for other in others:
        small = [w.casefold() for w in other.split()]
        if len(small) < 2 or len(small) >= len(words) - 1 or small == words:
            continue
        if any(words[i : i + len(small)] == small for i in range(len(words) - len(small) + 1)):
            return True
    return False


def split_listed_name(raw: str) -> tuple[str, str]:
    """A person as a page lists them: ``"Jane Doe Jane Doe | Deputy CTO"`` gives
    ("Jane Doe", "Deputy CTO"): the name once, cleaned, and what came after a bar as the title."""
    head, _, rest = raw.partition("|")
    return collapse_repeated_name(clean_person_name(head)), " ".join(rest.split())


def read_profile_title(title: str) -> tuple[str, str, str]:
    """A LinkedIn result title becomes (name, job title, employer); unknown parts are empty.

    ``"Jane Doe - CTO - Acme Energy | LinkedIn"`` gives all three. ``"Jane Doe - CTO at Acme"``
    gives the same from a headline. A headline with no employer in it (``"Jane Doe - The Grid
    Needs More Innovators"``) is kept as the title, and the employer is left empty rather than
    guessed from it.
    """
    body = re.sub(r"\s*[|\-\u2013]\s*LinkedIn\s*$", "", title.strip(), flags=re.IGNORECASE)
    parts = [p.strip() for p in re.split(r"\s+[-\u2013]\s+", body) if p.strip()]
    if not parts:
        return "", "", ""
    # a name shown twice is one person; what follows a bar in it is their title
    name, aside = split_listed_name(parts[0])
    if len(parts) == 1:
        return name, aside, ""
    if len(parts) >= 3:
        return name, parts[1], parts[-1]
    if len(parts) == 2:
        headline = parts[1]
        at = re.search(r"\s(?:at|@)\s+(.+)$", headline, flags=re.IGNORECASE)
        if at:
            employer = re.split(r"\s*[|,;]\s*", at.group(1))[0].rstrip(" .")
            return name, headline[: at.start()].strip(" ,|"), employer
        return name, headline, ""
    return name, "", ""


def display_name(name: str | None, domain: str) -> str:
    """What to call a company: its name if we have one, else the first label of its domain."""
    return name or domain.split(".")[0].title()
