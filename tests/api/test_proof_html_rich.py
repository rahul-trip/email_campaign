"""The public page prints every richer part, escaped, and never a link that is not http(s).
Invented people."""

from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from outbound.api import proof_html
from outbound.api.proof_html import CSP, FONT_PATH, render_not_found, render_page
from outbound.domain.enums import Track
from outbound.domain.proof_page import ASK_DEFAULT, ProofPageContent
from tests.domain.test_proof_rich import build, rich

EVIL = '<script>alert("x")</script>'


def hostile() -> dict[str, Any]:
    """Stored content as bad as it can be: markup in every text, and links that are not web."""
    bad_link = {"label": EVIL, "url": "javascript:alert(1)", "detail": EVIL}
    return {
        "person": EVIL,
        "headline": EVIL,
        "company": EVIL,
        "noticed": EVIL,
        "noticed_sources": [
            {"url": "javascript:alert(1)", "host": EVIL, "date": EVIL},
            {"url": "https://ok.example/a", "host": EVIL, "date": "2026-10-02"},
        ],
        "figures": [{"value": EVIL, "label": EVIL}],
        "done": [
            {
                "title": EVIL,
                "text": EVIL,
                "match": EVIL,
                "metric": {"value": EVIL, "label": EVIL},
                "how": {"problem": EVIL, "did": EVIL, "tradeoff": EVIL},
                "source": bad_link,
            }
        ],
        "shared_tech": [EVIL],
        "record": {"unit": EVIL, "items": [{"label": EVIL, "value": EVIL}], "source": bad_link},
        "looking_for": EVIL,
        "open_roles": [
            {"title": EVIL, "url": "data:text/html,x"},
            {"title": EVIL, "url": "https://j.example/1"},
        ],
        "ask": EVIL,
        "links": [bad_link, {"label": EVIL, "url": "https://l.example/x", "detail": EVIL}],
        "facts": [],
    }


def test_every_text_is_escaped_and_no_link_that_is_not_web_is_printed() -> None:
    html = render_page(ProofPageContent.from_json(hostile()))
    assert "<script>" not in html
    assert "javascript:" not in html and "data:text" not in html
    assert "&lt;script&gt;" in html
    assert 'href="https://ok.example/a"' in html and 'href="https://j.example/1"' in html
    assert 'rel="nofollow noopener noreferrer"' in html


def text_of(html: str) -> str:
    """The page's words as a reader sees them, one space apart, without the style."""
    return " ".join(re.sub(r"<[^>]+>", " ", html.split("</style>")[1]).split())


def test_the_rich_page_shows_each_part() -> None:
    said = text_of(render_page(build(rich())))
    for part in (
        "3.5+",
        "merged pull requests in retry-kit",
        "Read at news.example, 2 Oct 2026",
        "Acme is building Dispatch tooling with queue workers I have built",
        "14 merged pull requests in queue-workers",
        "The trade-off More moving parts to monitor.",
        "On both sides",
        "queue-workers 14",
        "Looking for: Backend engineer, Platform engineer",
        "Open at Acme Backend Engineer",
        "Reply Ask whether a short call makes sense",
        "Since 2019 · 14 public repositories",
    ):
        assert part in said, part


def content(**parts: Any) -> ProofPageContent:
    base = {
        "person": "Mira Test",
        "company": "Acme",
        "noticed": "n",
        "done": [{"title": "t", "text": "x"}],
    }
    return ProofPageContent.from_json({**base, **parts})


def test_a_corporate_persons_headings_are_not_about_building() -> None:
    page = build(rich())
    said = text_of(render_page(page, track=Track.CORPORATE))
    assert "At Acme Dispatch tooling with queue workers What I have done" in said
    assert "How I did it" in said
    for engineering in ("is building", "I have built", "How it was built", "their stack"):
        assert engineering not in said, engineering
    long = replace(page, company="A" * 40)
    assert "At your company" in render_page(long, track=Track.CORPORATE)
    assert render_page(page, track=Track.ENGINEERING) == render_page(page)


def test_a_minimal_page_leaves_the_new_sections_out() -> None:
    body = render_page(content()).split("</style>")[1]
    for left_out in (
        "On both sides",
        "Public record",
        "Open at",
        "Elsewhere",
        "Looking for",
        'class="figs"',
        "is building",
        "<details",
        'class="read"',
        'class="metric"',
        'class="once"',
        "None",
    ):
        assert left_out not in body, left_out
    assert ASK_DEFAULT in body  # a page with no ask has the plain one
    assert ASK_DEFAULT not in render_page(content(edited=["ask"]))  # the person emptied it


def test_an_old_page_shows_its_facts_once_each() -> None:
    old = content(
        headline="Backend engineer, 6 years of experience",
        facts=[
            {"key": "years", "text": "6 years of experience"},
            {"key": "github_since", "text": "GitHub account since 2019"},
            {"key": "github_repos", "text": "14 public repositories"},
            {"key": "notice_period", "text": "Notice period: 30 days"},
        ],
        links=[{"label": "GitHub", "url": "https://github.com/mira-test"}],
    )
    said = text_of(render_page(old))
    assert said.count("6 years of experience") == 1
    assert "GitHub account since 2019, 14 public repositories." in said
    assert "Notice period 30 days" in said
    hidden = text_of(render_page(replace(old, facts_hidden=("notice_period", "github_since"))))
    assert "30 days" not in hidden and "since 2019" not in hidden


def test_a_years_figure_takes_the_years_out_of_the_role_line() -> None:
    page = content(
        headline="Backend engineer, 6 years of experience",
        figures=[{"value": "6", "label": "years of experience"}],
    )
    assert 'class="role">Backend engineer</p>' in render_page(page)


def work(n: int, **more: Any) -> dict[str, Any]:
    return {"title": f"Work {n}", "text": "x", **more}


def test_a_text_that_only_repeats_its_title_is_said_once() -> None:
    html = render_page(content(done=[{"title": "Wrote a library", "text": "Wrote a library"}]))
    assert html.count("Wrote a library") == 1


def test_the_third_and_fourth_piece_of_work_fold_on_a_phone() -> None:
    html = render_page(content(done=[work(n) for n in range(4)]))
    assert html.count('<details class="fold wide">') == 2
    assert [f"Work {n}<small>" in html for n in range(4)] == [False, False, True, True]


def test_an_address_several_pieces_share_is_said_once() -> None:
    blog = {"label": "Website", "url": "https://mira.example/"}
    repo = {"label": "kit", "url": "https://github.com/mira-test/kit"}

    def said(*sources: dict[str, str] | None) -> str:
        done = [work(n, source=s) for n, s in enumerate(sources)]
        return text_of(render_page(content(done=done)))

    assert "Both are written up at mira.example ." in said(blog, blog)
    assert "All three are written up at" in said(blog, blog, blog)
    assert "All four are in the code at github.com/mira-test/kit" in said(repo, repo, repo, repo)
    assert "The first, second and fourth are written up at" in said(blog, blog, None, blog)
    alone = said(blog, repo)
    assert "Write-up mira.example" in alone and "Code github.com/mira-test/kit" in alone


def test_a_long_company_name_is_not_put_in_the_headings() -> None:
    done = [work(0, match="m")]
    role = [{"title": "Engineer", "url": "https://j.example/1"}]
    long = "A" * 29
    html = render_page(content(company=long, done=done, open_roles=role))
    assert "You are building" in html and "Open at your company" in html
    assert f"Written for <b>{long}</b>" in html
    assert f"{'A' * 28} is building" in render_page(content(company="A" * 28, done=done))


def test_more_than_three_links_fold_and_a_persons_order_is_kept() -> None:
    links = [
        {"label": "LinkedIn", "url": "https://www.linkedin.com/in/mira-test"},
        {"label": "GitHub (github.com/mira-test)", "url": "https://github.com/mira-test"},
        {"label": "mira.example", "url": "https://mira.example/talks"},
        {"label": "Website", "url": "https://mira.example/"},
    ]
    assert "more:" not in text_of(render_page(content(links=links[:3])))
    assert "2 more: LinkedIn, mira.example/talks" in text_of(render_page(content(links=links)))
    ordered = text_of(render_page(content(links=links, edited=["links"])))
    assert "1 more: Website" in ordered and "Link mira.example/talks" in ordered


def test_the_policy_allows_only_the_style_by_hash_and_this_servers_font() -> None:
    style = render_page(content()).split("<style>")[1].split("</style>")[0]
    digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
    assert dict(x.split(" ", 1) for x in CSP.split("; ")) == {
        "default-src": "'none'",
        "style-src": f"'sha256-{digest}'",
        "font-src": "'self'",
        "img-src": "'none'",
        "frame-ancestors": "'none'",
        "base-uri": "'none'",
        "form-action": "'none'",
    }
    for html in (render_page(build(rich())), render_not_found()):
        assert " style=" not in html and html.count("<style>") == 1
        assert not re.search(r"<(?:script|img|link|iframe|form)\b|@import", html)
        assert re.findall(r"url\(([^)]*)\)", html) == [FONT_PATH]


def test_the_font_is_one_public_file_cached_for_good(anonymous: TestClient) -> None:
    answer = anonymous.get(FONT_PATH)  # no sign-in
    assert answer.status_code == 200 and answer.content[:4] == b"wOF2"
    assert answer.headers["content-type"] == "font/woff2"
    assert answer.headers["cache-control"] == "public, max-age=31536000, immutable"
    for other in ("/fonts/", "/fonts/OFL.txt", "/fonts/../proof_html.py"):
        assert b"wOF2" not in (found := anonymous.get(other)).content
        assert found.status_code == 404, other
    licence = Path(proof_html.__file__).parent / "static" / "OFL.txt"
    assert "Reserved Font Name" in licence.read_text()
