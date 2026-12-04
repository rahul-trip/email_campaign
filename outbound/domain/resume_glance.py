"""What a résumé says at a glance, read by code from its text (no model): the person's name, their
latest role, their years of work and a few skills. Shown on the résumé card right after the upload,
so the person sees what was understood; the profile drafted later is what they check. No I/O."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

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
_DASH = "\u2013\u2014"  # en and em dash, as résumés write ranges and separators
_YEARS_SAID = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years|yrs)\b", re.IGNORECASE)
_RANGE = re.compile(
    rf"\b((?:19|20)\d{{2}})\s*(?:[-{_DASH}]|to)\s*((?:19|20)\d{{2}}|present|current|now|today)\b",
    re.IGNORECASE,
)
_NAME_WORD = re.compile("^[A-Z][a-zA-Z'\u2019.-]{0,30}$")
_HEADINGS = {"resume", "résumé", "curriculum vitae", "cv", "profile", "summary", "experience"}


@dataclass(frozen=True)
class Glance:
    name: str = ""
    role: str = ""
    years: int | None = None
    skills: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {"name": self.name, "role": self.role, "years": self.years, "skills": self.skills}

    @property
    def empty(self) -> bool:
        return not (self.name or self.role or self.years is not None or self.skills)


def _lines(text: str) -> list[str]:
    edges = f" |•·-{_DASH},"
    return [re.sub(r"\s+", " ", line).strip(edges) for line in text.splitlines() if line.strip()]


def _name(lines: list[str]) -> str:
    """The first of the top lines that reads as a name: two to four capitalised words, nothing
    else. A line like "Jo Onboard, backend engineer" gives the part before the comma."""
    for line in lines[:6]:
        head = re.split(rf"\s*[,|{_DASH}]\s*| - ", line)[0].strip()
        words = head.split()
        if head.lower() in _HEADINGS or not 2 <= len(words) <= 4 or len(head) > 40:
            continue
        if all(_NAME_WORD.match(w) for w in words) and not _ROLE_WORDS.search(head):
            return head
    return ""


def _role(lines: list[str], name: str) -> str:
    """The first short line (or the part after the name) that names a role."""
    for line in lines[:40]:
        part = line
        if name and line.startswith(name):
            part = line[len(name) :].strip(f" ,|{_DASH}-")
        for piece in re.split(rf"\s*[|•·]\s*|\s+[{_DASH}]\s+", part):
            piece = re.split(r"\s+(?:with|at|for|in|since)\s+", piece.strip(" ,."))[0]
            dated = re.search(r"\d{4}", piece)
            if 3 <= len(piece) <= 60 and _ROLE_WORDS.search(piece) and not dated:
                return piece[0].upper() + piece[1:]
    return ""


def _years(text: str, year: int) -> int | None:
    """Years of work: what the résumé says ("6+ years"), else the span of its date ranges."""
    said = [int(m.group(1)) for m in _YEARS_SAID.finditer(text) if 0 < int(m.group(1)) <= 50]
    if said:
        return max(said)
    starts, ends = [], []
    for m in _RANGE.finditer(text):
        start = int(m.group(1))
        end = year if not m.group(2)[0].isdigit() else int(m.group(2))
        if start <= end <= year:
            starts.append(start)
            ends.append(end)
    if not starts:
        return None
    span = max(ends) - min(starts)
    return span if 0 < span <= 50 else None


def _skills(text: str, most: int) -> list[str]:
    found: list[tuple[int, int, str]] = []
    for order, skill in enumerate(SKILLS):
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


def glance(text: str | None, year: int, *, most_skills: int = 5) -> Glance:
    """What code can read from a résumé's text with fair confidence. Any part may be empty."""
    if not text or not text.strip():
        return Glance()
    lines = _lines(text)
    name = _name(lines)
    return Glance(
        name=name,
        role=_role(lines, name),
        years=_years(text, year),
        skills=_skills(text, most_skills),
    )
