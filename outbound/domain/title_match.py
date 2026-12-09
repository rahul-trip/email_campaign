"""Matching a wanted job title against the title of a person found at a company.

Pure and table-driven. A title is read into a function (recruiting, HR, engineering ...), a
seniority tier and a few qualifiers; two titles are scored from those. The function counts
more than the seniority, an exact title scores highest, a close synonym next, a related
function lower, and a different function scores nothing. Every score comes with a reason a
person can read ("Matches 'Talent Acquisition Manager'").

To teach it a new abbreviation or synonym, add a row to ``ABBREVIATIONS``, ``PHRASES`` or
``FUNCTIONS``; there is no logic to change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Abbreviations, spelled out word by word (after punctuation is dropped).
ABBREVIATIONS: dict[str, str] = {
    "ceo": "chief executive officer",
    "cto": "chief technology officer",
    "cfo": "chief financial officer",
    "coo": "chief operating officer",
    "cio": "chief information officer",
    "cmo": "chief marketing officer",
    "cro": "chief revenue officer",
    "chro": "chief human resources officer",
    "cpo": "chief people officer",  # product people write "chief product officer" in full
    "vp": "vice president",
    "svp": "senior vice president",
    "evp": "executive vice president",
    "avp": "assistant vice president",
    "md": "managing director",
    "hr": "human resources",
    "hrbp": "human resources business partner",
    "hrd": "human resources director",
    "ta": "talent acquisition",
    "tam": "talent acquisition manager",
    "sr": "senior",
    "jr": "junior",
    "mgr": "manager",
    "dir": "director",
    "eng": "engineering",
    "swe": "software engineer",
    "sde": "software engineer",
    "recruiting": "recruiter",
    "recruitment": "recruiter",
    "recruiters": "recruiter",
    "headhunter": "recruiter",
    "managers": "manager",
    "directors": "director",
    "leaders": "leader",
}

# Phrases spelled one way, longest first.
PHRASES: tuple[tuple[str, str], ...] = (
    ("people and culture", "human resources"),
    ("people operations", "human resources"),
    ("people ops", "human resources"),
    ("people partner", "human resources business partner"),
    ("people team", "human resources"),
    ("talent partner", "recruiter"),
    ("talent scout", "recruiter"),
    ("talent acquisition", "recruiter"),
    ("talent sourcer", "recruiter"),
    ("talent sourcing", "recruiter"),
    ("sourcer", "recruiter"),
    ("l and d", "learning and development"),
    ("head of", "head"),
    ("vice president of", "vice president"),
    ("director of", "director"),
    ("manager of", "manager"),
    ("lead of", "lead"),
)

# Function name -> words (after the tables above) that name it. A function is found when one
# of its words is in the title; the first function in the table that matches wins, so the
# narrow ones come first.
FUNCTIONS: dict[str, frozenset[str]] = {
    "recruiting": frozenset({"recruiter"}),
    "hr": frozenset({"human", "people", "hrbp"}),
    "learning": frozenset({"learning", "training"}),
    "engineering": frozenset(
        {
            "engineering",
            "engineer",
            "software",
            "developer",
            "technology",
            "technical",
            "devops",
            "sre",
            "architect",
            "platform",
            "backend",
            "frontend",
            "fullstack",
        }
    ),
    "data": frozenset({"data", "analytics", "ai", "ml", "machine"}),
    "product": frozenset({"product"}),
    "design": frozenset({"design", "designer", "ux"}),
    "sales": frozenset({"sales", "revenue", "business development"}),
    "marketing": frozenset({"marketing", "growth", "brand"}),
    "finance": frozenset({"finance", "financial", "accounting", "accountant"}),
    "legal": frozenset({"legal", "counsel", "compliance"}),
    "operations": frozenset({"operations", "operational", "process", "services"}),
    "leadership": frozenset({"founder", "cofounder", "owner", "president", "executive", "ceo"}),
}

# The chief of a function, so "chief technology officer" reads as engineering at the top tier.
_CHIEF_OF: dict[str, str] = {
    "technology": "engineering", "information": "engineering", "human": "hr", "people": "hr",
    "product": "product", "marketing": "marketing", "revenue": "sales", "financial": "finance",
    "operating": "operations", "executive": "leadership",
}  # fmt: skip

# Functions that answer for one another, with how much of the score is kept.
RELATED: dict[frozenset[str], int] = {
    frozenset({"recruiting", "hr"}): 45,
    frozenset({"hr", "learning"}): 35,
    frozenset({"recruiting", "learning"}): 25,
    frozenset({"engineering", "data"}): 35,
    frozenset({"hr", "operations"}): 25,
    frozenset({"engineering", "product"}): 25,
}

# Words that turn "talent", "people" or "sourcing" into something that is not HR.
FALSE_FRIENDS = frozenset(
    {"show", "shows", "producer", "booker", "booking", "artist", "casting", "actor", "model",
     "entertainment", "music", "film", "tv", "procurement", "supply", "purchasing", "vendor",
     "strategic", "analytics", "analyst", "data"}
)  # fmt: skip
_HR_WORDS = frozenset({"recruiter", "acquisition", "human", "hrbp"})

# Company names that sound like a staffing agency.
_AGENCY = re.compile(
    r"\b(?:staffing|recruit\w*|manpower|headhunt\w*|executive search|talent solutions|"
    r"placements?|search partners|resourcing|workforce solutions)\b",
    re.IGNORECASE,
)

# Seniority tiers, the title word that sets each one.
TIER_NAMES = {
    0: "intern",
    1: "individual",
    2: "senior",
    3: "manager",
    4: "head",
    5: "vp",
    6: "chief",
}
_TIER_WORDS: tuple[tuple[int, frozenset[str]], ...] = (
    (6, frozenset({"chief", "founder", "cofounder", "owner", "president"})),
    (5, frozenset({"vice"})),
    (4, frozenset({"head", "director"})),
    (3, frozenset({"manager", "lead", "leader", "supervisor"})),
    (2, frozenset({"senior", "principal", "staff", "sr"})),
    (0, frozenset({"intern", "trainee", "student", "assistant"})),
)

# "Head of Solutions Engineering" sells: it answers a wanted title only if that names the same side.
CUSTOMER_SIDE = frozenset(
    {"solutions", "sales", "support", "customer", "customers", "success", "field", "presales"}
)
MATCH_MIN = 50
_FILLER = frozenset({"of", "the", "and", "for", "at", "in", "to", "a", "an", "team", "global"})
_LOWER_STEP, _HIGHER_STEP = 25, 6


def normalise(title: str) -> list[str]:
    """The words of a title with punctuation dropped and abbreviations and synonym phrases
    spelled out: "Sr. TA - India" and "Senior Talent Acquisition, India" read alike."""
    text = " " + " ".join(re.findall(r"[^\W_]+", title.lower().replace("&", " and "))) + " "
    for word, spelled in ABBREVIATIONS.items():
        text = re.sub(rf"(?<= ){re.escape(word)}(?= )", spelled, text)
    text = text.replace(" co founder ", " cofounder ")
    for phrase, spelled in PHRASES:
        text = text.replace(f" {phrase} ", f" {spelled} ")
    return [w for w in text.split() if w not in _FILLER]


@dataclass(frozen=True)
class ParsedTitle:
    words: tuple[str, ...]
    function: str | None
    tier: int
    qualifiers: frozenset[str]


def parse(title: str) -> ParsedTitle:
    words = normalise(title)
    given = set(words)
    function = None
    for name, vocabulary in FUNCTIONS.items():
        if given & vocabulary:
            function = name
            break
    # "talent" and "people" are HR vocabulary only inside it; "sourcing" only as a recruiter's.
    if function is None and ("talent" in given or "people" in given):
        function = "hr"
    if function in ("hr", "recruiting") and given & FALSE_FRIENDS and not given & _HR_WORDS:
        function = None
    if function == "recruiting" and given & {"procurement", "supply", "purchasing", "vendor"}:
        function = None
    if "chief" in given:
        for word in words:
            if word in _CHIEF_OF:
                function = _CHIEF_OF[word]
                break
    if function is None and given & {"founder", "cofounder", "owner"}:
        function = "leadership"
    tier = 1
    for level, vocabulary in _TIER_WORDS:
        if given & vocabulary:
            tier = level
            break
    qualifiers = frozenset(given & {"technical", "india", "senior", "global", "regional", "it"})
    if given & CUSTOMER_SIDE:
        qualifiers |= {"commercial"}
    return ParsedTitle(tuple(words), function, tier, qualifiers)


@dataclass(frozen=True)
class Match:
    score: int  # 0 to 100
    reason: str  # for a person to read; empty when nothing matched
    wanted: str | None = None

    @property
    def matches(self) -> bool:
        return self.score >= MATCH_MIN


NO_MATCH = Match(0, "")


def agency_like(company: str | None) -> bool:
    """Whether a company name sounds like a staffing or recruiting agency. A title cannot say
    whether a recruiter is in-house, so this only nudges the order."""
    return bool(company and _AGENCY.search(company))


def match_title(wanted: str, found: str | None, company: str | None = None) -> Match:
    """How well a found person's title answers a wanted one."""
    if not found or not found.strip():
        return NO_MATCH
    w, f = parse(wanted), parse(found)
    if not w.words or not f.words:
        return NO_MATCH
    if ("commercial" in f.qualifiers) != ("commercial" in w.qualifiers):
        return NO_MATCH
    if sorted(w.words) == sorted(f.words):
        score, how = 100, f"Matches '{wanted}'"
    elif w.function is None or f.function is None:
        return NO_MATCH
    else:
        if w.function == f.function:
            base, kind = 90, "same function"
        else:
            base = RELATED.get(frozenset({w.function, f.function}), 0)
            kind = "related function"
            if not base:
                return NO_MATCH
        gap = f.tier - w.tier
        score = base - (-gap * _LOWER_STEP if gap < 0 else gap * _HIGHER_STEP)
        if w.tier == f.tier and w.function == f.function:
            score = 92
        if "technical" in w.qualifiers and "technical" not in f.qualifiers:
            score -= 2
        score = max(score, 0)
        how = f"Matches '{wanted}' ({kind}, {TIER_NAMES[f.tier]} level)"
    if f.function in ("recruiting",) and agency_like(company):
        score, how = max(score - 15, 0), how + "; the company name sounds like an agency"
    return Match(score, how if score else "", wanted)


def best_match(
    wanted: list[str] | tuple[str, ...], found: str | None, company: str | None = None
) -> Match:
    """The best of the wanted titles (the earlier one wins a tie)."""
    best = NO_MATCH
    for title in wanted:
        m = match_title(title, found, company)
        if m.score > best.score:
            best = m
    return best
