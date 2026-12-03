"""The public page prints every richer part, escaped, and never a link that is not http(s).
Invented people."""

from __future__ import annotations

from typing import Any

from outbound.api.proof_html import render_page
from outbound.domain.proof_page import ProofPageContent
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


def test_the_rich_page_shows_each_part() -> None:
    html = render_page(build(rich()))
    for said in (
        "3.5+",
        "merged pull requests in retry-kit",
        "news.example, 2026-10-02".replace(", ", " · "),
        "Relates to: Dispatch tooling with queue workers",
        "14 merged pull requests in queue-workers",
        "More moving parts to monitor.",
        "Technology we share",
        "queue-workers: 14",
        "Looking for: Backend engineer, Platform engineer",
        "Backend Engineer",
        "Ask whether a short call makes sense",
        "Since 2019 · 14 public repositories",
    ):
        assert said in html, said


def test_a_minimal_page_leaves_the_new_sections_out() -> None:
    html = render_page(
        ProofPageContent.from_json(
            {
                "person": "Mira Test",
                "company": "Acme",
                "noticed": "n",
                "done": [{"title": "t", "text": "x"}],
            }
        )
    )
    for left_out in ("Technology we share", "Open roles", "Ask</h2>", "Looking for", "figs"):
        assert left_out not in html.split("</style>")[1], left_out
