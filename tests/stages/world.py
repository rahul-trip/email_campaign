"""Fake vendors for end-to-end tests: a whole engine with only the outside world replaced."""

from __future__ import annotations

import re
from typing import Any

from outbound.domain.job_boards import BoardRef
from outbound.pipeline import Providers
from outbound.providers.errors import ProviderError
from outbound.providers.ports import (
    CodeProfile,
    CodeRepo,
    CompanyMention,
    FinderResult,
    JobPosting,
    PageLink,
    PageText,
    PersonQuery,
    SourceQuery,
    VerificationResult,
    VerificationStatus,
)
from tests.stages.fakes import (
    SEEKER_REPLIES,
    FakeDirectory,
    FakeLlm,
    FakeMailbox,
    FakeRegistry,
    FakeSearch,
)

PROFILE = {
    "reviewed_at": "2026-10-18T00:00:00+00:00",
    "company_name": "Quantra",
    "narrative": "We forecast renewable output.",
    "value_propositions": ["Cuts forecast error 20-35%"],
    "signature_name": "Sam Lee",
    "signature_title": "CPO, Quantra",
    "legal_name": "Quantra Energy Ltd",
    "postal_address": "1 Main St, Leeds",
    "registration_details": "Company no. 99999999",
    "contact_info": "sam@quantra.example",
}


class SiteSearch(FakeSearch):
    """Every site has a team page naming Jane Doe (none when its name holds "noonehere"), and a
    footer that shows its legal form."""

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        self.extracted.append(urls)
        domain = urls[0].split("//")[1]
        label = domain.split(".")[0]
        return [
            PageText(
                url=f"https://{domain}",
                text=f"{domain} builds grid forecasting software.",
                # the careers link of a job seeker's research: the company's own job board
                links=(PageLink(text="Careers", url=f"https://jobs.lever.co/{label}"),)
                if links
                else (),
            ),
            PageText(
                url=f"https://{domain}/team",
                # A site whose name holds "noonehere" names no one: nobody to write to there.
                text="Our team builds the product together."
                if "noonehere" in label
                else "Our leadership team. Jane Doe is our Chief Technology Officer and leads "
                "the engineering group, with twenty years in energy software and data.",
            ),
            PageText(
                url=f"https://{domain}/contact",
                text=f"{domain} Ltd. Registered in England and Wales. Company number 01234567.",
            ),
        ]


# A line "Key: value" in a résumé or document is a fact the fake model reports, quoting the line.
_FACT_LINES = {
    "name": "signature_name",
    "headline": "signature_title",
    "location": "location",
    "years": "years",
    "skills": "technologies",
    "roles": "roles_sought",
    "achievement": "case_studies",
    "wants": "geographic_focus",
    "notice": "notice_period",
    "overlap": "overlap_hours",
    "size": "company_sizes",  # startup, scaleup or large
    "kind": "kind",
    "avoid": "avoid",
}
_FACT_LISTS = ("technologies", "roles_sought")
_SITE_SAYS = "builds grid forecasting software"


def seeker_profile_found(user: str) -> dict[str, Any]:
    """The fake draft of a job seeker's profile, with ``candidates`` so What we found has facts
    with sources (the e2e server's reply; every quote really stands in the source it names).

    - A line ``Key: value`` in a résumé, LinkedIn export or document (``Name``, ``Headline``,
      ``Location``, ``Years``, ``Skills``, ``Roles``, ``Achievement``, ``Wants``, ``Notice``,
      ``Overlap``, and for the job search ``Size`` (startup, scaleup or large), ``Kind``,
      ``Avoid``) is that fact, quoted as the line; the draft's own field takes it too.
    - For the corporate track: ``Employer: Name`` is the current employer, ``Former: Name`` an
      earlier one, ``Private: term = words to use`` a name to keep private.
    - A website gives the headline "Backend engineer", so a résumé with another headline is a
      choice to make.
    - A drafted fact no line gives is said to come from the first text source (quoting its first
      line), so a draft from a website and GitHub alone keeps its values.
    """
    reply = dict(SEEKER_REPLIES["seeker_profile"])
    blocks = re.findall(r"--- \[(\d+)\] ([^\n]*)\n(.*?)\n</untrusted>", user, re.DOTALL)
    found: dict[str, list[dict[str, Any]]] = {key: [] for key in _FACT_LINES.values()}
    texts = [(int(n), label, text) for n, label, text in blocks if not label.startswith("GitHub")]
    for n, label, text in texts:
        for line in text.splitlines():
            said = re.match(r"\s*(\w+):\s*(\S.*)$", line)
            key = _FACT_LINES.get(said.group(1).lower()) if said else None
            if not said or not key:
                continue
            value = said.group(2).strip()
            values = [v.strip() for v in value.split(",")] if key in _FACT_LISTS else [value]
            found[key] += [{"value": v, "source": n, "quote": line.strip()} for v in values if v]
            if key in ("company_sizes", "kind", "avoid"):
                continue  # candidates only: the draft's own fields have no such key
            if key in _FACT_LISTS or key == "case_studies":
                reply[key] = [c["value"] for c in found[key]]
            elif len(found[key]) == 1:
                reply[key] = int(value) if key == "years" and value.isdigit() else value
        if label.startswith("Website") and _SITE_SAYS in text:
            found["signature_title"].append(
                {"value": "Backend engineer", "source": n, "quote": _SITE_SAYS}
            )
    if texts:
        n, _, text = texts[0]
        quote = text.strip().splitlines()[0][:150].strip()
        for key in ("signature_name", "years", "geographic_focus", *_FACT_LISTS, "case_studies"):
            if not found[key]:
                values = reply[key] if isinstance(reply[key], list) else [reply[key]]
                found[key] = [{"value": v, "source": n, "quote": quote} for v in values if v]
    reply["company_name"] = reply["signature_name"]
    reply["candidates"] = found
    whole = "\n".join(text for _, _, text in texts)
    reply["employers"] = [
        {"name": name.strip(), "current": kind == "Employer"}
        for kind, name in re.findall(r"^(Employer|Former): (.+)$", whole, re.MULTILINE)
    ]
    reply["private_terms"] = [
        {"term": term.strip(), "safe_phrase": phrase.strip(), "quote": line}
        for line, term, phrase in re.findall(r"^(Private: (.+?) = (.+))$", whole, re.MULTILINE)
    ]
    return reply


class FakeGitHub:
    """GitHub with one known user, "octocat" (the e2e server's code host: no network)."""

    name = "github"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def profile(self, username: str) -> CodeProfile | None:
        self.calls.append(username)
        if username.lower() != "octocat":
            return None
        return CodeProfile(
            username="octocat",
            created_at="2011-01-25T18:44:36Z",
            public_repos=1,
            bio="Builds tools.",
            blog="",
            repos=(
                CodeRepo(name="grid", language="Python", url="https://github.com/octocat/grid"),
            ),
        )


class FakeJobBoard:
    """Public job boards with no network. A board whose name holds ``mismatch`` lists only sales
    roles (open roles, none that suit an engineer), one that holds ``quiet`` lists nothing, one
    that holds ``down`` fails, and every other lists two engineering roles and a sales one."""

    name = "job_boards"

    def __init__(self) -> None:
        self.calls: list[BoardRef] = []
        self.links: list[PageLink] = []
        self.pages_asked: list[str] = []

    def careers_links(self, url: str) -> list[PageLink]:
        self.pages_asked.append(url)
        return list(self.links)

    def postings(self, board: BoardRef) -> list[JobPosting]:
        self.calls.append(board)
        if "down" in board.name:
            raise ProviderError(self.name, "the feed is down")
        if (
            "quiet" in board.name or "lowfit" in board.name
        ):  # a company that does not fit hires nobody
            return []
        sales = JobPosting(title="Account Executive", place="London", published="2026-11-20")
        if "mismatch" in board.name:
            return [sales, JobPosting(title="Recruiter", place="Remote", remote="yes")]
        host = f"https://{board.page_host}/{board.name}"
        return [
            sales,
            JobPosting(
                title="Backend Engineer",
                place="Remote (Europe)",
                remote="yes",
                team="Engineering",
                published="2026-12-01",
                url=f"{host}/1",
            ),
            JobPosting(
                title="Senior Software Engineer",
                place="Berlin",
                remote="no",
                published="2026-11-28",
                url=f"{host}/2",
            ),
        ]


class FakeHiringSource:
    """A source of companies that are hiring (Hacker News "Who is hiring?", the curated job
    boards), with invented ``.test`` companies. It answers only a job seeker's query (the one
    that asks for hiring companies), so a seller's discovery is unchanged, and it leaves out the
    websites it is told are known."""

    def __init__(self, name: str, companies: list[tuple[str, str, str]]) -> None:
        self.name = name
        self.queries: list[SourceQuery] = []
        self._mentions = [
            CompanyMention(
                name=company,
                domain=domain,
                description=blurb,
                source=name,
                source_url=f"https://{domain}/jobs",
                evidence=f"{company} is hiring engineers.",
            )
            for company, domain, blurb in companies
        ]

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        self.queries.append(query)
        if not query.hiring_only:
            return []
        known = set(query.exclude_domains)
        return [m for m in self._mentions if m.domain not in known][:limit]


HN_COMPANIES = [
    ("Fernwick Energy", "fernwick-energy-q7x.com", "Grid analytics in Python, remote-friendly."),
    (
        "Lumen Harbour",
        "lumenharbour-q7x.com",
        "Battery dispatch software, hiring backend engineers.",
    ),
]
BOARD_COMPANIES = [
    ("Tidewater Data", "tidewater-data-q7x.com", "Forecasting platform for wind operators."),
    (
        "Brightmoor Systems",
        "brightmoor-q7x.com",
        "Energy trading tools with a remote engineering team.",
    ),
]


class AutoFinder:
    name = "finder"

    def __init__(self) -> None:
        self.calls = 0

    def find(self, person: PersonQuery, domain: str) -> FinderResult:
        self.calls += 1
        address = f"{person.first_name}.{person.last_name}@{domain}".lower()
        return FinderResult(email=address, provider=self.name)


class AllValid:
    name = "verifier"

    def __init__(self) -> None:
        self.calls = 0

    def verify(self, email: str) -> VerificationResult:
        self.calls += 1
        # A domain named "catchall-..." accepts every address, so none can be proven.
        catch_all = email.partition("@")[2].startswith("catchall-")
        status = VerificationStatus.CATCH_ALL if catch_all else VerificationStatus.VALID
        return VerificationResult(email=email, status=status, provider=self.name)


class World:
    """Everything the pipeline talks to, kept so a test can look at what was used."""

    def __init__(self, *, hiring_companies: bool = False) -> None:
        """``hiring_companies`` adds invented hiring companies to a job seeker's discovery (the
        browser tests' server asks for them); without it a job seeker's sources find nothing,
        as before."""
        self.search = SiteSearch()
        self.llm = FakeLlm()
        self.finder = AutoFinder()
        self.verifier = AllValid()
        self.mailbox = FakeMailbox()
        self.registry = FakeRegistry([])
        self.directory = FakeDirectory()  # a company source, standing in for the YC directory
        self.github = FakeGitHub()
        self.job_board = FakeJobBoard()
        # invented hiring companies for a job seeker's first search (sellers never see them)
        self.hn_hiring = FakeHiringSource("hn_hiring", HN_COMPANIES)
        self.hiring_boards = FakeHiringSource("hiring_boards", BOARD_COMPANIES)
        self.hiring_companies = hiring_companies

    def providers(self) -> Providers:
        return Providers(
            search=self.search,
            llm=self.llm,
            finders=[self.finder],
            verifier=self.verifier,
            registry=self.registry,
            mailbox=self.mailbox,
            company_sources=[self.directory, self.hn_hiring, self.hiring_boards]
            if self.hiring_companies
            else [self.directory],
            job_board=self.job_board,
        )
