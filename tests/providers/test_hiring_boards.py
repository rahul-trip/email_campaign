"""The curated job-board list (S7): rows are validated at load, a search reads only the boards
that suit it (at most MAX_BOARDS), skips one that fails and keeps companies with an engineering
or keyword role. Every company and board is invented; no network."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from outbound.domain.job_boards import BoardRef
from outbound.providers.adapters.hiring_boards import (
    DATA_FILE,
    MAX_BOARDS,
    HiringBoards,
    load_boards,
)
from outbound.providers.errors import ProviderError
from outbound.providers.ports import JobPosting, SourceQuery
from scripts.check_hiring_boards import check
from tests.providers.helpers import mock_client


def row(name: str, **kw: Any) -> dict[str, Any]:
    slug = name.lower().replace(" ", "")
    return {
        "name": name,
        "domain": f"{slug}-example.io",
        "vendor": "greenhouse",
        "board": slug,
        "size": "startup",
        "regions": ["Germany"],
        "remote": False,
        "tags": ["fintech"],
        **kw,
    }


def write(tmp_path: Path, rows: list[dict[str, Any]]) -> Path:
    path = tmp_path / "boards.json"
    path.write_text(json.dumps(rows))
    return path


def post(title: str, place: str = "Worldwide", remote: str = "yes") -> JobPosting:
    return JobPosting(title=title, place=place, remote=remote)


class FakeBoards:
    def __init__(self, postings: dict[str, Any]) -> None:
        self.postings_by_board = postings
        self.asked: list[BoardRef] = []

    def postings(self, board: BoardRef) -> list[JobPosting]:
        self.asked.append(board)
        answer = self.postings_by_board.get(board.name, [post("Backend Engineer")])
        if isinstance(answer, Exception):
            raise answer
        return list(answer)


def search(
    tmp_path: Path,
    rows: list[dict[str, Any]],
    fake: FakeBoards,
    query: SourceQuery,
    limit: int = 20,
) -> list[Any]:
    return HiringBoards(boards=fake, path=write(tmp_path, rows)).find(query, limit=limit)


def test_the_shipped_file_loads_and_every_row_is_valid() -> None:
    boards = load_boards(DATA_FILE)
    assert all(b.ref.api_url().startswith("https://") and b.name and b.domain for b in boards)
    assert HiringBoards(boards=FakeBoards({})).find(SourceQuery(), limit=3) is not None


@pytest.mark.parametrize(
    "bad",
    [
        {"name": ""},
        {"domain": "not a domain"},
        {"vendor": "workday"},
        {"vendor": "ashby", "eu": True},  # Ashby has no EU host
        {"board": "../evil"},
        {"board": "a b"},
        {"regions": "Germany"},
        {"remote": "yes"},
        {"tags": [3]},
        {"eu": "yes"},
        {"size": "huge"},
        {"size": None},
    ],
)
def test_a_bad_row_is_rejected_at_load_with_its_name(tmp_path: Path, bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="hiring boards row 1"):
        load_boards(write(tmp_path, [row("Good Co"), {**row("Bad Co"), **bad}]))


def test_a_file_that_is_not_a_list_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "boards.json"
    path.write_text("{}")
    with pytest.raises(ValueError, match="list"):
        load_boards(path)


def test_the_eu_flag_picks_the_eu_host_and_checked_and_eng_roles_are_ignored(
    tmp_path: Path,
) -> None:
    rows = [row("Eu Co", eu=True, checked="2026-12-04", eng_roles=7), row("Us Co")]
    eu, us = load_boards(write(tmp_path, rows))
    assert eu.ref.api_url().startswith("https://boards-api.eu.greenhouse.io/")
    assert eu.ref.page_host == "boards.eu.greenhouse.io"
    assert us.ref.api_url().startswith("https://boards-api.greenhouse.io/")


def test_regions_and_remote_decide_which_rows_suit(tmp_path: Path) -> None:
    rows = [
        row("Berlin Co", regions=["Germany"]),
        row("Pune Co", regions=["Pune"]),
        row("Anywhere Co", regions=["USA"], remote=True),
        row("Boston Co", regions=["USA"]),
    ]
    found = search(tmp_path, rows, FakeBoards({}), SourceQuery(regions=("India",)))
    assert [m.name for m in found] == ["Pune Co", "Anywhere Co"]
    europe = search(tmp_path, rows, FakeBoards({}), SourceQuery(regions=("Europe",)))
    assert [m.name for m in europe] == ["Berlin Co", "Anywhere Co"]
    assert len(search(tmp_path, rows, FakeBoards({}), SourceQuery())) == 4


def test_at_most_max_boards_are_read(tmp_path: Path) -> None:
    rows = [row(f"Company{n:02d}") for n in range(MAX_BOARDS + 5)]
    fake = FakeBoards({})
    found = search(tmp_path, rows, fake, SourceQuery())
    assert len(fake.asked) == MAX_BOARDS and len(found) == MAX_BOARDS


def test_a_failing_board_is_skipped_not_the_search(tmp_path: Path) -> None:
    fake = FakeBoards({"brokeco": ProviderError("job_boards", "gone", status_code=404)})
    found = search(tmp_path, [row("Broke Co"), row("Fine Co")], fake, SourceQuery())
    assert [m.name for m in found] == ["Fine Co"]


def test_only_engineering_or_keyword_roles_keep_a_company(tmp_path: Path) -> None:
    fake = FakeBoards(
        {
            "salesco": [post("Account Executive"), post("Office Manager")],
            "dataco": [post("Senior Data Scientist")],
            "cookco": [post("Pastry Chef"), post("Sous Chef")],
        }
    )
    rows = [row("Sales Co"), row("Data Co"), row("Cook Co")]
    assert [m.name for m in search(tmp_path, rows, fake, SourceQuery())] == ["Data Co"]
    # A word of the query keeps a company whose roles are not engineering ones.
    found = search(tmp_path, rows, fake, SourceQuery(keywords=("pastry",)))
    assert [m.name for m in found] == ["Data Co", "Cook Co"]


def test_keyword_hits_in_name_and_tags_rank_the_boards(tmp_path: Path) -> None:
    rows = [row("Alpha Co", tags=["retail"]), row("Beta Co", tags=["logistics", "robotics"])]
    found = search(tmp_path, rows, FakeBoards({}), SourceQuery(keywords=("logistics",)))
    assert [m.name for m in found] == ["Beta Co", "Alpha Co"]


def test_the_mention_says_what_was_found(tmp_path: Path) -> None:
    fake = FakeBoards(
        {
            "acme": [
                post("Backend Engineer"), post("SRE"), post("Platform Engineer"),
                post("Mobile Developer"), post("Chef"),
            ]
        }
    )  # fmt: skip
    rows = [row("Acme", regions=["Germany", "France"], vendor="lever", tags=["fintech", "b2b"])]
    (mention,) = search(tmp_path, rows, fake, SourceQuery())
    assert mention.source == "hiring_boards"
    assert mention.domain == "acme-example.io"
    assert mention.country == "Germany" and mention.tags == ("fintech", "b2b")
    assert mention.source_url == "https://jobs.lever.co/acme"
    assert mention.evidence == (
        "4 open engineering roles on their job board, e.g. Backend Engineer; SRE; Platform Engineer"
    )


def test_exclude_domains_and_limit(tmp_path: Path) -> None:
    rows = [row("One Co"), row("Two Co"), row("Three Co")]
    fake = FakeBoards({})
    found = search(tmp_path, rows, fake, SourceQuery(exclude_domains=("TWOCO-example.io",)))
    assert [m.name for m in found] == ["One Co", "Three Co"]
    fake = FakeBoards({})
    assert len(search(tmp_path, rows, fake, SourceQuery(), limit=1)) == 1
    assert len(fake.asked) == 3  # all are read (to order them by roles), then cut to the limit


def test_boards_are_read_through_the_public_feeds_by_default(tmp_path: Path) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"jobs": [{"title": "Backend Engineer", "id": 1}]})

    path = write(tmp_path, [row("Eu Co", eu=True)])
    found = HiringBoards(client=mock_client(handler), path=path).find(SourceQuery(), limit=5)
    assert [m.name for m in found] == ["Eu Co"]
    assert seen == ["https://boards-api.eu.greenhouse.io/v1/boards/euco/jobs"]


def test_the_check_script_reports_and_drops_boards_that_404(tmp_path: Path) -> None:
    path = write(tmp_path, [row("Live Co"), row("Gone Co")])

    def handler(request: httpx.Request) -> httpx.Response:
        if "goneco" in request.url.path:
            return httpx.Response(404)
        return httpx.Response(200, json={"jobs": [{"title": "Engineer"}, {"title": "Chef"}]})

    lines: list[str] = []
    pauses: list[float] = []
    gone = check(
        path, client=mock_client(handler), write=True, sleep=pauses.append, out=lines.append
    )
    assert gone == ["Gone Co"] and pauses == [1.0]  # one request a second
    assert lines[0] == "Live Co\tgreenhouse\tliveco\tok\t2\t1"
    assert [r["name"] for r in json.loads(path.read_text())] == ["Live Co"]


def test_only_engineering_roles_in_the_asked_place_are_counted(tmp_path: Path) -> None:
    fake = FakeBoards(
        {
            "adyen": [
                post("Backend Engineer", "Bengaluru", "no"),
                post("Data Engineer", "Bengaluru, India", "no"),
                post("Engineering Lead", "Amsterdam", "no"),
                post("Platform Engineer", "Remote, US only", "yes"),
                post("Mobile Engineer", "Remote anywhere", "yes"),
                post("Senior Sales Engineer", "Bengaluru", "no"),
                post("Solutions Engineer", "Bengaluru", "no"),
                post("Customer Support Engineer", "Bengaluru", "no"),
                post("Pre-Sales Engineer", "Bengaluru", "no"),
                post("Field Engineer", "Bengaluru", "no"),
                post("IT Engineer", "Bengaluru", "no"),
                post("Customer Success Engineer", "Bengaluru", "no"),
            ],
            "elsewhere": [post("Backend Engineer", "Amsterdam", "no")],
        }
    )
    rows = [row("Adyen", regions=["India"]), row("Elsewhere", regions=["India"])]
    found = search(tmp_path, rows, fake, SourceQuery(regions=("India",)))
    assert [m.name for m in found] == ["Adyen"]  # none of Elsewhere's roles is in India
    assert found[0].evidence == (
        "3 open engineering roles on their job board, "
        "e.g. Backend Engineer; Data Engineer; Mobile Engineer"
    )


def test_a_europe_brief_counts_european_countries_and_no_regions_counts_every_place(
    tmp_path: Path,
) -> None:
    fake = FakeBoards({"euco": [post("Backend Engineer", "Berlin, Germany", "no"),
                                post("Data Engineer", "Austin, US", "no")]})  # fmt: skip
    rows = [row("Eu Co")]
    europe = search(tmp_path, rows, fake, SourceQuery(regions=("Europe",)))
    assert europe[0].evidence.startswith("1 open engineering roles")
    anywhere = search(tmp_path, rows, fake, SourceQuery())
    assert anywhere[0].evidence.startswith("2 open engineering roles")


def test_rows_naming_the_region_are_read_before_remote_ones_then_by_roles(
    tmp_path: Path,
) -> None:
    rows = [row(f"Remote{n}", regions=["USA"], remote=True) for n in range(MAX_BOARDS)] + [
        row("Pune Co", regions=["Pune"]),
        row("Pune Two", regions=["India"]),
    ]
    fake = FakeBoards(
        {
            "puneco": [post("Backend Engineer", "Pune", "no")],
            "punetwo": [post("Backend Engineer", "Pune", "no"), post("SRE", "Pune", "no")],
        }
    )
    found = search(tmp_path, rows, fake, SourceQuery(regions=("India",)))
    assert [b.name for b in fake.asked[:2]] == ["puneco", "punetwo"]  # named before remote
    assert len(fake.asked) == MAX_BOARDS
    assert [m.name for m in found[:3]] == ["Pune Two", "Pune Co", "Remote0"]  # roles, then rank


def test_example_titles_name_keyword_titles_first_then_individual_contributors(
    tmp_path: Path,
) -> None:
    fake = FakeBoards(
        {
            "acme": [
                post("Director of Engineering"), post("Engineering Manager"),
                post("Site Reliability Engineer"), post("Backend Engineer"),
                post("Head of Platform"), post("Data Engineer"),
            ]
        }
    )  # fmt: skip
    (mention,) = search(tmp_path, [row("Acme")], fake, SourceQuery(keywords=("backend",)))
    assert mention.evidence.endswith(
        "e.g. Backend Engineer; Site Reliability Engineer; Data Engineer"
    )
    (plain,) = search(tmp_path, [row("Acme")], fake, SourceQuery())
    assert plain.evidence.endswith(
        "e.g. Site Reliability Engineer; Backend Engineer; Data Engineer"
    )
    assert plain.evidence.startswith("4 open")  # "Head of Platform" counts, listed last


def test_consultant_graduate_intern_and_recruiter_roles_are_not_engineering_unless_asked(
    tmp_path: Path,
) -> None:
    fake = FakeBoards(
        {
            "acme": [
                post("Engineering Consultant"), post("Graduate Program Engineer"),
                post("Software Engineer Intern"), post("Technical Recruiter"),
                post("International Backend Engineer"),
            ]
        }
    )  # fmt: skip
    (mention,) = search(tmp_path, [row("Acme")], fake, SourceQuery())
    assert mention.evidence == (
        "1 open engineering roles on their job board, e.g. International Backend Engineer"
    )
    (asked,) = search(tmp_path, [row("Acme")], fake, SourceQuery(keywords=("intern",)))
    assert asked.evidence.startswith("2 open") and "Software Engineer Intern" in asked.evidence


def test_a_row_without_a_size_is_rejected_naming_the_row(tmp_path: Path) -> None:
    bad = row("Sizeless Co")
    del bad["size"]
    with pytest.raises(ValueError, match=r"hiring boards row 1 \(Sizeless Co\)"):
        load_boards(write(tmp_path, [row("Good Co"), bad]))


def sized_rows() -> list[dict[str, Any]]:
    return [
        row("Small Co", size="startup"),
        row("Mid Co", size="scaleup"),
        row("Big Co", size="large"),
    ]


def test_the_sizes_filter_keeps_only_the_accepted_classes(tmp_path: Path) -> None:
    def names_for(**kw: Any) -> list[str]:
        return [m.name for m in search(tmp_path, sized_rows(), FakeBoards({}), SourceQuery(**kw))]

    assert names_for(sizes=("startup",)) == ["Small Co"]
    assert names_for(sizes=("large",)) == ["Big Co"]
    assert names_for(sizes=("startup", "scaleup")) == ["Small Co", "Mid Co"]
    assert names_for(sizes=()) == ["Small Co", "Mid Co", "Big Co"]


def test_a_skipped_size_is_never_read(tmp_path: Path) -> None:
    fake = FakeBoards({})
    search(tmp_path, sized_rows(), fake, SourceQuery(sizes=("large",)))
    assert [b.name for b in fake.asked] == ["bigco"]


def test_the_mention_carries_the_size_label_and_description(tmp_path: Path) -> None:
    rows = [row("Big Co", size="large", tags=["fintech", "payments"]), row("Tagless", tags=[])]
    big, tagless = search(tmp_path, rows, FakeBoards({}), SourceQuery())
    assert big.size == "Large company"
    assert big.description == "Large company (more than 2,000 people). fintech, payments."
    assert tagless.size == "Start-up"
    assert tagless.description == "Start-up (fewer than 200 people)."


def test_the_size_filter_applies_before_the_max_boards_cap(tmp_path: Path) -> None:
    rows = [row(f"Small{n:02d}", size="startup") for n in range(MAX_BOARDS + 3)]
    rows.append(row("Last Big", size="large"))
    fake = FakeBoards({})
    found = search(tmp_path, rows, fake, SourceQuery(sizes=("large",)))
    assert [m.name for m in found] == ["Last Big"] and len(fake.asked) == 1


def test_a_posting_in_new_york_counts_for_the_united_states(tmp_path: Path) -> None:
    fake = FakeBoards({"nyco": [post("Backend Engineer", "New York, NY", "no")]})
    found = search(
        tmp_path,
        [row("Ny Co", regions=["US"])],
        fake,
        SourceQuery(regions=("United States",)),
    )
    assert [m.name for m in found] == ["Ny Co"]


def test_europe_suits_a_row_in_any_european_country(tmp_path: Path) -> None:
    rows = [row("Madrid Co", regions=["Spain"]), row("Oslo Co", regions=["Norway"]),
            row("Tokyo Co", regions=["Japan"])]  # fmt: skip
    found = search(tmp_path, rows, FakeBoards({}), SourceQuery(regions=("Europe",)))
    assert [m.name for m in found] == ["Madrid Co", "Oslo Co"]


def remote_rows() -> list[dict[str, Any]]:
    return [row("Office Co"), row("Remote Co", remote=True)]


def test_a_remote_search_without_regions_counts_only_remote_postings(tmp_path: Path) -> None:
    fake = FakeBoards(
        {
            "officeco": [post("Backend Engineer", "Berlin", "no")],
            "remoteco": [post("Backend Engineer", "Berlin", "no"), post("Data Engineer", "Remote")],
        }
    )
    found = search(tmp_path, remote_rows(), fake, SourceQuery(remote=True))
    assert [m.name for m in found] == ["Remote Co"]
    assert "1 open engineering roles" in found[0].evidence
    both = search(tmp_path, remote_rows(), fake, SourceQuery())
    assert {m.name for m in both} == {"Office Co", "Remote Co"}  # without remote: as before


def test_a_place_that_says_remote_counts_as_remote(tmp_path: Path) -> None:
    fake = FakeBoards({"officeco": [post("Backend Engineer", "Remote - Europe", "unknown")]})
    found = search(tmp_path, [row("Office Co")], fake, SourceQuery(remote=True))
    assert [m.name for m in found] == ["Office Co"]


def test_rows_flagged_remote_rank_first_in_a_remote_search_without_regions(tmp_path: Path) -> None:
    rows = [row("Office Co"), row("Remote Co", remote=True)]
    fake = FakeBoards(
        {"remoteco": [post("Backend Engineer")], "officeco": [post("Backend Engineer")]}
    )
    ranked = search(tmp_path, rows, fake, SourceQuery(remote=True), limit=1)
    assert [m.name for m in ranked] == ["Remote Co"]
    assert next(b.name for b in fake.asked) == "remoteco"


def test_a_remote_search_with_regions_keeps_todays_rule(tmp_path: Path) -> None:
    fake = FakeBoards(
        {
            "officeco": [post("Backend Engineer", "Berlin, Germany", "no")],
            "remoteco": [post("Backend Engineer", "Remote - Japan", "yes")],
        }
    )
    rows = [row("Office Co"), row("Remote Co", remote=True)]
    query = SourceQuery(regions=("Germany",), remote=True)
    plain = SourceQuery(regions=("Germany",))
    assert [m.name for m in search(tmp_path, rows, fake, query)] == ["Office Co"]
    assert search(tmp_path, rows, fake, query) == search(tmp_path, rows, fake, plain)


def test_a_workable_row_and_a_keka_row_load_and_give_mentions_with_their_page(
    tmp_path: Path,
) -> None:
    rows = [
        row("Wk Co", vendor="workable", board="wkco"),
        row("Kk Co", vendor="keka", board="kkco"),
        row("Old Co", vendor="ashby", board="oldco"),
    ]
    boards = load_boards(write(tmp_path, rows))
    assert [b.ref for b in boards] == [
        BoardRef("workable", "wkco"),
        BoardRef("keka", "kkco"),
        BoardRef("ashby", "oldco"),
    ]
    found = search(tmp_path, rows, FakeBoards({}), SourceQuery())
    assert {m.name: m.source_url for m in found} == {
        "Wk Co": "https://apply.workable.com/wkco/",
        "Kk Co": "https://kkco.keka.com/careers/",
        "Old Co": "https://jobs.ashbyhq.com/oldco",
    }


@pytest.mark.parametrize("vendor", ["workable", "keka"])
def test_a_workable_or_keka_row_has_no_eu_form_and_a_plain_board_name(
    tmp_path: Path, vendor: str
) -> None:
    with pytest.raises(ValueError, match="hiring boards row 0"):
        load_boards(write(tmp_path, [row("Eu Co", vendor=vendor, board="euco", eu=True)]))
    if vendor == "keka":
        with pytest.raises(ValueError, match="hiring boards row 0"):
            load_boards(write(tmp_path, [row("Dot Co", vendor=vendor, board="a.b")]))


def test_a_keka_board_is_one_check_in_the_script_even_though_it_is_three_requests(
    tmp_path: Path,
) -> None:
    seen: list[str] = []
    portal = "/ats/documents/11111111-2222-3333-4444-555555555555/careerportal/page.html"

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/careers/":
            return httpx.Response(200, text=f'<iframe src="{portal}"></iframe>')
        if request.url.path == portal:
            return httpx.Response(200, text="identifier: 'abc-123'")
        return httpx.Response(200, json=[{"id": 1, "title": "Backend Engineer"}])

    lines: list[str] = []
    pauses: list[float] = []
    path = write(tmp_path, [row("Kk Co", vendor="keka", board="kkco")])
    gone = check(path, client=mock_client(handler), sleep=pauses.append, out=lines.append)
    assert gone == [] and pauses == []
    assert lines == ["Kk Co\tkeka\tkkco\tok\t1\t1"]
    assert len(seen) == 3


def test_board_for_domain_reads_the_shipped_list() -> None:
    from outbound.providers.adapters.hiring_boards import board_for_domain

    ref = board_for_domain("careers.adyen.com")
    assert ref is not None and (ref.vendor, ref.name) == ("greenhouse", "adyen")
    assert board_for_domain("no-such-company.example") is None
