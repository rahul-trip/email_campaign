"""Fake vendors for end-to-end tests: a whole engine with only the outside world replaced."""

from __future__ import annotations

from outbound.domain.job_boards import BoardRef
from outbound.pipeline import Providers
from outbound.providers.errors import ProviderError
from outbound.providers.ports import (
    CodeProfile,
    CodeRepo,
    FinderResult,
    JobPosting,
    PageLink,
    PageText,
    PersonQuery,
    VerificationResult,
    VerificationStatus,
)
from tests.stages.fakes import FakeDirectory, FakeLlm, FakeMailbox, FakeRegistry, FakeSearch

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
    """Every site has a team page naming Jane Doe, and a footer that shows its legal form."""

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
                text="Our leadership team. Jane Doe is our Chief Technology Officer and leads "
                "the engineering group, with twenty years in energy software and data.",
            ),
            PageText(
                url=f"https://{domain}/contact",
                text=f"{domain} Ltd. Registered in England and Wales. Company number 01234567.",
            ),
        ]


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

    def postings(self, board: BoardRef) -> list[JobPosting]:
        self.calls.append(board)
        if "down" in board.name:
            raise ProviderError(self.name, "the feed is down")
        if "quiet" in board.name:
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
        return VerificationResult(email=email, status=VerificationStatus.VALID, provider=self.name)


class World:
    """Everything the pipeline talks to, kept so a test can look at what was used."""

    def __init__(self) -> None:
        self.search = SiteSearch()
        self.llm = FakeLlm()
        self.finder = AutoFinder()
        self.verifier = AllValid()
        self.mailbox = FakeMailbox()
        self.registry = FakeRegistry([])
        self.directory = FakeDirectory()  # a company source, standing in for the YC directory
        self.github = FakeGitHub()
        self.job_board = FakeJobBoard()

    def providers(self) -> Providers:
        return Providers(
            search=self.search,
            llm=self.llm,
            finders=[self.finder],
            verifier=self.verifier,
            registry=self.registry,
            mailbox=self.mailbox,
            company_sources=[self.directory],
            job_board=self.job_board,
        )
