"""What a résumé says at a glance, read by code from its text (no model): the person's name, their
latest role and employer, their years of work and a few skills. Shown on the résumé card right
after the upload, so the person sees what was understood; the profile drafted later is what they
check. A website gets one line the same way: its first sentence. No I/O."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from outbound.domain.enums import Track

# Skills recognised by name, as they are usually written. Matched as whole words, case-insensitive.
SKILLS = (
    "Python", "Go", "Golang", "Java", "Kotlin", "Scala", "Rust", "C++", "C#", "C", "Ruby", "PHP",
    "JavaScript", "TypeScript", "Node.js", "React", "Next.js", "Vue", "Angular", "Svelte", "Django",
    "Flask", "FastAPI", "Spring", "Rails", ".NET", "Swift", "Elixir", "Haskell", "SQL",
    "PostgreSQL", "MySQL", "MongoDB", "Redis", "Kafka", "Elasticsearch", "Spark", "Airflow",
    "dbt", "Snowflake", "BigQuery", "AWS", "GCP", "Azure", "Kubernetes", "Docker", "Terraform",
    "Ansible", "Linux", "GraphQL", "gRPC", "PyTorch", "TensorFlow", "LLM", "Pandas", "Ceph", "Bash",
)  # fmt: skip
# Skills that are also ordinary words or letters: counted only from a list (after a comma or
# a colon) so "Go to market" or "C grade" do not count.
_AMBIGUOUS = {"Go", "C", "Swift", "Spring", "Rails", "Bash"}
_ROLE_WORDS = re.compile(
    r"\b(engineer|developer|programmer|architect|scientist|analyst|designer|manager|lead|"
    r"director|head of|consultant|intern|founder|cto|sre|devops|administrator|researcher)\b",
    re.IGNORECASE,
)
# The corporate track's skills and the nouns that make a line name a role. Its role words are
# the engineering ones and more, so a résumé that moved between the two is still read.
CORPORATE_SKILLS = (
    "Total Rewards", "Compensation", "Benefits", "Global Equity", "Equity Administration",
    "Salary Benchmarking", "Payroll", "HRIS", "Workday", "SuccessFactors", "Oracle HCM",
    "Darwinbox", "SAP", "HR Operations", "Shared Services", "Process Improvement", "Six Sigma",
    "Lean", "Kaizen", "Change Management", "Stakeholder Management", "Learning and Development",
    "Instructional Design", "Facilitation", "Power BI", "Tableau", "Excel",
)  # fmt: skip
_CORPORATE_ROLE_WORDS = re.compile(
    _ROLE_WORDS.pattern[:-3]
    + r"|specialist|partner|executive|officer|coordinator|generalist|associate|trainer|"
    r"facilitator|advisor|adviser|chro|hrbp)\b",
    re.IGNORECASE,
)


def _role_words(track: Track) -> re.Pattern[str]:
    return _CORPORATE_ROLE_WORDS if track is Track.CORPORATE else _ROLE_WORDS


_DASH = "\u2013\u2014"  # en and em dash, as résumés write ranges and separators
_YEARS_SAID = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years|yrs)\b", re.IGNORECASE)
_RANGE = re.compile(
    rf"\b((?:19|20)\d{{2}})\s*(?:[-{_DASH}]|to|till|until)\s*(?:[a-z]{{3,9}}\.?\s+)?((?:19|20)\d{{2}}|present|current|now|today|date|ongoing)\b",
    re.IGNORECASE,
)
# An employer written first on a line and followed by prose: "Acme Industries Inc. Leads ...".
_LEGAL_HEAD = re.compile(
    r"^((?:[A-Z][\w&'-]*\s+){1,4}?(?:Inc|Ltd|LLC|LLP|Corp|Corporation|GmbH|PLC|Limited|"
    r"Incorporated)\b\.?)"
)
_NAME_WORD = re.compile("^[A-Z][a-zA-Z'\u2019.-]{0,30}$")
# A company's legal form, dropped where the employer is shown ("Gridco Ltd" reads as "Gridco").
_LEGAL = re.compile(
    r"[\s,]+(?:l\.?l\.?c|l\.?l\.?p|ltd|limited|inc|incorporated|corp|corporation|gmbh|plc|"
    r"pvt\.?\s*ltd|private\s+limited|pty\.?\s*ltd)\.?$",
    re.IGNORECASE,
)
_NOT_EMPLOYER = re.compile(
    r"\d|,|\b(remote|hybrid|on-?site|full[- ]time|part[- ]time|contract)\b", re.I
)
# A function or department noun a job title or team name holds, never an employer.
_TITLE_NOUN = re.compile(
    r"\b(administration|administrative|support|operations|accounting|bookkeeping|procurement|"
    r"recruitment|recruiting|payroll|admin)\b",
    re.I,
)
_HEADINGS = {"resume", "résumé", "curriculum vitae", "cv", "profile", "summary", "experience"}


@dataclass(frozen=True)
class Glance:
    name: str = ""
    role: str = ""
    years: int | None = None
    skills: list[str] = field(default_factory=list)
    employer: str = ""  # where the role is held, without its legal form

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "role": self.role,
            "employer": self.employer,
            "years": self.years,
            "skills": self.skills,
        }

    @property
    def empty(self) -> bool:
        return not (self.name or self.role or self.years is not None or self.skills)


def _lines(text: str) -> list[str]:
    edges = f" |•·-{_DASH},"
    return [re.sub(r"\s+", " ", line).strip(edges) for line in text.splitlines() if line.strip()]


def _name(lines: list[str], track: Track) -> str:
    """The first of the top lines that reads as a name: two to four capitalised words, nothing
    else. A line like "Jo Onboard, backend engineer" gives the part before the comma."""
    for line in lines[:6]:
        head = re.split(rf"\s*[,|{_DASH}]\s*| - ", line)[0].strip()
        words = head.split()
        if head.lower() in _HEADINGS or not 2 <= len(words) <= 4 or len(head) > 40:
            continue
        if all(_NAME_WORD.match(w) for w in words) and not _role_words(track).search(head):
            return head
    return ""


def employer_name(text: str, track: Track = Track.ENGINEERING) -> str:
    """An employer as it is shown: no legal form ("Gridco Technologies LLC" is "Gridco
    Technologies"), or empty when the words do not read as an employer."""
    name = text.strip(f" ,.|{_DASH}-")
    while (cut := _LEGAL.sub("", name)) != name:
        name = cut.strip(" ,.")
    skills = CORPORATE_SKILLS if track is Track.CORPORATE else SKILLS
    known = {s.lower() for s in skills}
    if not 2 <= len(name) <= 60 or not name[0].isupper() or name.lower() in known:
        return ""
    if _role_words(track).search(name) or _NOT_EMPLOYER.search(name):
        return ""
    if track is Track.CORPORATE and (_is_title_phrase(name) or _TITLE_NOUN.search(name)):
        return ""
    return name


# A phrase that ends in one of these words names a function or a job, not a company.
_FUNCTION_END = re.compile(
    r"\b(administration|operations|support|management|executive|analyst|officer|specialist|"
    r"associate|coordinator|assistant|manager)\s*$",
    re.IGNORECASE,
)


def looks_like_title(name: str) -> bool:
    """A job title or function, not a private employer term ("Stock administration"). Read after
    Unicode NFKC, so a ligature ("Oﬃcer") is read as the word it spells."""
    name = unicodedata.normalize("NFKC", name)
    return bool(
        _is_title_phrase(name)
        or _TITLE_NOUN.search(name)
        or _FUNCTION_END.search(name.strip(" .,;"))
        or _role_words(Track.CORPORATE).search(name)
    )


def _is_title_phrase(name: str) -> bool:
    """A job-title or department phrase, not an employer: it holds a skill or function the
    corporate track knows ("Total Rewards (Global Equity)"), or brackets."""
    if "(" in name or ")" in name:
        return True
    return any(
        re.search(rf"(?<!\w){re.escape(s)}(?!\w)", name, re.IGNORECASE) for s in CORPORATE_SKILLS
    )


def employers_in(
    text: str | None, year: int, track: Track = Track.CORPORATE
) -> list[tuple[str, bool]]:
    """The employers a résumé's dated jobs name, newest first, as ``(name, current)``. The name
    is the part of a dated line, or of the line above or below it, that reads as an employer and
    not as a title; read by code, a job it cannot read is left out."""
    if not text or not text.strip():
        return []
    lines = _lines(text)
    found: list[tuple[int, int, str, bool]] = []
    for at, line in enumerate(lines):
        match = _RANGE.search(line)
        if match is None:
            continue
        current = not match.group(2)[0].isdigit()
        end = year if current else int(match.group(2))
        near = [_RANGE.sub("", line), *(lines[i] for i in (at - 1, at + 1) if 0 <= i < len(lines))]
        for part in near:
            head = _LEGAL_HEAD.match(part)
            pieces = [head.group(1)] if head else []
            pieces += re.split(rf"\s*[|•·,]\s*|\s+[-{_DASH}]\s+|\s+(?:at|@|with)\s+", part)
            name = next((n for p in pieces if (n := employer_name(p, track))), "")
            if name:
                if not any(n.lower() == name.lower() for _, _, n, _ in found):
                    found.append((end, int(match.group(1)), name, current))
                break
    found.sort(key=lambda r: (-r[0], -r[1]))
    out = [(name, current) for _, _, name, current in found]
    # Only the newest open-ended job is current; every other employer is a former one.
    first = next((i for i, (_, cur) in enumerate(out) if cur), None)
    return [(n, i == first) for i, (n, _) in enumerate(out)]


def _role(lines: list[str], name: str, track: Track) -> tuple[str, str]:
    """The first short line (or the part after the name) that names a role, and the employer
    written beside it: "Role - Employer", "Role | Employer" or "Role at Employer"."""
    for line in lines[:40]:
        part = line
        if name and line.startswith(name):
            part = line[len(name) :].strip(f" ,|{_DASH}-")
        if (
            track is Track.CORPORATE
        ):  # "Role - Employer  2021 - Present": the dates are not the employer
            part = _RANGE.sub("", part).strip(f" ,|{_DASH}-")
        pieces = re.split(rf"\s*[|•·]\s*|\s+[-{_DASH}]\s+", part)
        for at, whole in enumerate(pieces):
            halves = re.split(r"\s+(?:with|at|for|in|since|@)\s+", whole.strip(" ,."), maxsplit=1)
            piece = halves[0]
            dated = re.search(r"\d{4}", piece)
            if 3 <= len(piece) <= 60 and _role_words(track).search(piece) and not dated:
                held = re.search(r"\s+(?:at|@)\s+", whole)
                beside = halves[1] if held and len(halves) > 1 else ""
                if not beside and len(halves) == 1 and at + 1 < len(pieces):
                    beside = pieces[at + 1]
                return piece[0].upper() + piece[1:], employer_name(beside, track)
    return "", ""


def years_evidence(text: str, year: int) -> tuple[int, str] | None:
    """Years of work and the words of the text they come from: what the résumé says ("6+
    years"), else the span of its date ranges (quoting the earliest range)."""
    said = [
        (int(m.group(1)), m.group(0))
        for m in _YEARS_SAID.finditer(text)
        if 0 < int(m.group(1)) <= 50
    ]
    if said:
        return max(said, key=lambda pair: pair[0])
    spans: list[tuple[int, int, str]] = []
    for m in _RANGE.finditer(text):
        start = int(m.group(1))
        end = year if not m.group(2)[0].isdigit() else int(m.group(2))
        if start <= end <= year:
            spans.append((start, end, m.group(0)))
    if not spans:
        return None
    first = min(spans, key=lambda s: s[0])
    span = max(s[1] for s in spans) - first[0]
    return (span, first[2]) if 0 < span <= 50 else None


def _years(text: str, year: int) -> int | None:
    """Years of work: what the résumé says ("6+ years"), else the span of its date ranges."""
    found = years_evidence(text, year)
    return found[0] if found else None


def _skills(text: str, most: int, track: Track) -> list[str]:
    found: list[tuple[int, int, str]] = []
    for order, skill in enumerate(CORPORATE_SKILLS if track is Track.CORPORATE else SKILLS):
        word = re.escape(skill)
        if skill in _AMBIGUOUS:
            pattern = rf"(?:^|[,:;(/]\s*){word}(?=\s*(?:[,;)/]|$))"
            hits = len(re.findall(pattern, text, re.MULTILINE))
        else:
            hits = len(re.findall(rf"(?<![\w.+#]){word}(?![\w+#])", text, re.IGNORECASE))
        if hits:
            found.append((-hits, order, "Go" if skill == "Golang" else skill))
    out: list[str] = []
    for _, _, skill in sorted(found):
        if skill not in out:
            out.append(skill)
    return out[:most]


def glance(
    text: str | None, year: int, *, most_skills: int = 5, track: Track = Track.ENGINEERING
) -> Glance:
    """What code can read from a résumé's text with fair confidence. Any part may be empty."""
    if not text or not text.strip():
        return Glance()
    lines = _lines(text)
    name = _name(lines, track)
    role, employer = _role(lines, name, track)
    return Glance(
        name=name,
        role=role,
        years=_years(text, year),
        skills=_skills(text, most_skills, track),
        employer=employer,
    )


def site_glance(text: str | None, limit: int = 120) -> str:
    """What a website is about, in its own first words: the first sentence of the stored page
    text that reads as one (four words or more), cut at a word. Empty when there is none."""
    for line in (text or "").splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if len(line.split()) < 4:
            continue  # a menu, a title of one or two words
        sentence = re.split(r"(?<=[.!?])\s", line, maxsplit=1)[0]
        if len(sentence) <= limit:
            return sentence
        return sentence[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return ""


@dataclass(frozen=True)
class HeldRole:
    """A job a résumé lists: its title and the years it was held (the current one ends now)."""

    title: str
    start: int
    end: int

    @property
    def years(self) -> int:
        return max(1, self.end - self.start)


_MONTH_END = re.compile(
    r"[\s,(]*\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*$", re.I
)


_JUNK_TITLE = re.compile(
    r"\b(?:inc|ltd|pvt|llc|llp|plc|corp|gmbh)\b\.?|\b(?:belt|certified|certification|course)\b",
    re.I,
)


def clean_corporate_title(text: str) -> str:
    """A corporate title as the résumé reads: ligatures made plain ("\ufb00" is "ff") and a month
    left at its end taken off ("Global HR Operations Analyst Jul" is "...Analyst")."""
    plain = " ".join(unicodedata.normalize("NFKC", text).split())
    return _MONTH_END.sub("", plain).strip(f" ,.|{_DASH}-")


def is_resume_junk(text: str) -> bool:
    """Whether a phrase read off a résumé is no job title: a company ("Walmart Inc. Global retail
    leader"), a certificate or a skills list ("Operations Management Process Management
    Training & Development"), or longer than seven words. Corporate track only."""
    plain = unicodedata.normalize("NFKC", text)
    words = re.findall(r"[\w'&]+", plain)
    management = sum(1 for w in words if w.lower() == "management")
    return bool(_JUNK_TITLE.search(plain)) or len(words) > 7 or management >= 2


def _title_in(line: str, track: Track) -> str:
    title = _title_in_raw(line, track)
    if track is Track.CORPORATE and title:
        title = clean_corporate_title(title)
        if is_resume_junk(title):
            return ""
    return title


def _title_in_raw(line: str, track: Track) -> str:
    """The role title written on a line, without the dates or the employer beside it. On the
    corporate track a dated line's whole title-and-department part is kept ("Manager - Total
    Rewards (Global Equity)"), where the engineering track cuts at the first separator."""
    if track is Track.CORPORATE and (hit := _RANGE.search(line)):
        head = _MONTH_END.sub("", line[: hit.start()]).strip(f" ,.|{_DASH}-")
        if (
            3 <= len(head) <= 90
            and _role_words(track).search(head)
            and not re.search(r"\d{4}", head)
        ):
            return head
    for piece in re.split(rf"\s*[|•·,]\s*|\s+[-{_DASH}]\s+|\s+(?:at|@)\s+|\(", line):
        piece = _RANGE.sub("", piece).strip(f" ,.|{_DASH}-)")
        if (
            3 <= len(piece) <= 70
            and _role_words(track).search(piece)
            and not re.search(r"\d{4}", piece)
        ):
            return piece
    return ""


def held_roles(text: str | None, year: int, track: Track = Track.ENGINEERING) -> list[HeldRole]:
    """Every job the résumé dates, newest first: a line with a date range gives the years, and
    the title is on that line or the line just above or below. Read by code, never a model; a
    job it cannot read is left out, not guessed."""
    if not text or not text.strip():
        return []
    lines = _lines(text)
    found: list[HeldRole] = []
    for at, line in enumerate(lines):
        match = _RANGE.search(line)
        if match is None:
            continue
        start = int(match.group(1))
        end = year if not match.group(2)[0].isdigit() else int(match.group(2))
        if not start <= end <= year:
            continue
        near = [line, *(lines[i] for i in (at - 1, at + 1) if 0 <= i < len(lines))]
        title = next((t for part in near if (t := _title_in(part, track))), "")
        if title and HeldRole(title, start, end) not in found:
            found.append(HeldRole(title, start, end))
    return sorted(found, key=lambda r: (-r.end, -r.start))
