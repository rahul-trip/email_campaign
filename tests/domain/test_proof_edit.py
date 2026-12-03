"""A person's edit of their proof page: add, remove, reorder and empty every part, their own
addresses, achievements chosen from the profile, their words kept over a rewrite, and the
engine's version restored. Invented people."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.proof_edit import (
    apply_edit,
    choices,
    stored_after_edit,
    stored_after_rewrite,
    stored_restored,
)
from outbound.domain.proof_page import (
    LIMITS,
    ProofPageContent,
    ProofPageError,
    build_content,
)
from tests.domain.test_proof_rich import PROFILE, build, rich

PAGE = build(rich())
SMALL = build_content(
    person="Mira Test",
    headline="",
    company="Acme",
    noticed="Your team moves jobs to queues.",
    items=[("One", "Moved a job to workers.", None), ("Two", "Ran a queue.", None)],
    options=(),
    facts=(),
)


def edit(content: ProofPageContent, **parts: Any) -> ProofPageContent:
    return apply_edit(content, parts, PROFILE)[0]


# ------------------------------------------------------------------ pieces of work


def test_remove_reorder_and_edit_pieces_of_work() -> None:
    done = edit(
        SMALL,
        done=[
            {"index": 1, "title": "Two, first", "text": "Ran a queue."},
            {"index": 0, "title": "One", "text": "Moved a job."},
        ],
    ).done
    assert [d.title for d in done] == ["Two, first", "One"]
    assert [
        d.title
        for d in edit(SMALL, done=[{"index": 1, "title": "Two", "text": "Ran a queue."}]).done
    ] == ["Two"]


def test_an_item_keeps_its_source_metric_and_how_unless_told() -> None:
    done = edit(PAGE, done=[{"index": 0, "title": "New title", "text": "New text."}]).done[0]
    assert done.source is not None and done.metric is not None and done.how is not None
    assert done.match
    emptied = edit(
        PAGE,
        done=[
            {
                "index": 0,
                "title": "T",
                "text": "X.",
                "metric": None,
                "how": None,
                "match": "",
                "source": None,
            }
        ],
    ).done[0]
    assert (
        emptied.metric is None
        and emptied.how is None
        and emptied.match == ""
        and emptied.source is None
    )
    assert emptied.source_kind == "none"


def test_a_new_item_is_written_by_hand_or_chosen_from_the_profile() -> None:
    by_hand = edit(
        SMALL,
        done=[
            {"index": 0, "title": "A", "text": "B."},
            {"title": "Mine", "text": "Wrote a thing."},
        ],
    ).done
    assert [d.title for d in by_hand] == ["A", "Mine"]
    [choice] = choices(PROFILE)
    chosen = edit(
        SMALL, done=[{"index": 0, "title": "A", "text": "B."}, {"achievement": choice.n}]
    ).done[1]
    assert chosen.title == choice.title and chosen.text == choice.text
    assert (
        len(chosen.title) <= LIMITS["done"]["title"] and len(chosen.text) <= LIMITS["done"]["text"]
    )
    renamed = edit(
        SMALL,
        done=[
            {"index": 0, "title": "A", "text": "B."},
            {"achievement": choice.n, "title": "Queues"},
        ],
    ).done[1]
    assert renamed.title == "Queues" and renamed.text == choice.text


def test_up_to_four_pieces_of_work_when_a_person_edits() -> None:
    four = [{"title": f"T{n}", "text": "Did it."} for n in range(4)]
    assert len(edit(SMALL, done=four).done) == 4
    with pytest.raises(ProofPageError) as raised:
        edit(SMALL, done=[*four, {"title": "T5", "text": "Did it."}])
    assert raised.value.field == "done"


@pytest.mark.parametrize(
    ("done", "field"),
    [
        ([], "done"),
        ([{"index": 7, "title": "A", "text": "B."}], "done[0].index"),
        (
            [{"index": 0, "title": "A", "text": "B."}, {"index": 0, "title": "A", "text": "B."}],
            "done",
        ),
        ([{"achievement": 99}], "done[0].achievement"),
        ([{"title": "", "text": "B."}], "done[0].title"),
        ([{"title": "A", "text": ""}], "done[0].text"),
        ([{"title": "A" * 81, "text": "B."}], "done[0].title"),
        ([{"title": "A", "text": "B" * 201}], "done[0].text"),
        ([{"title": "A", "text": "B.", "match": "m" * 91}], "done[0].match"),
        (
            [{"title": "A", "text": "B.", "metric": {"value": "1234567", "label": "x"}}],
            "done[0].metric.value",
        ),
        ([{"title": "A", "text": "B.", "how": {"did": "d" * 281}}], "done[0].how.did"),
        ([{"title": "<b>A</b>", "text": "B."}], "done[0].title"),
        ([{"title": "A", "text": "**bold** B."}], "done[0].text"),
        ([{"title": "A", "text": "[x](https://e.example) B."}], "done[0].text"),
        ([{"title": "A", "text": "- a list"}], "done[0].text"),
        ([{"title": "A", "text": "see https://evil.example"}], "done[0].text"),
        ([{"title": "A", "text": "Verified by me."}], "done[0].text"),
        (
            [{"title": "A", "text": "B.", "source": {"url": "http://plain.example"}}],
            "done[0].source.url",
        ),
    ],
)
def test_refusals_name_the_field(done: list[dict[str, Any]], field: str) -> None:
    with pytest.raises(ProofPageError) as raised:
        edit(SMALL, done=done)
    assert raised.value.field == field and str(raised.value)


def test_an_over_long_text_is_refused_naming_the_limit() -> None:
    with pytest.raises(ProofPageError, match="200 or fewer"):
        edit(SMALL, done=[{"title": "A", "text": "B" * 250}])


def test_an_older_longer_text_stays_when_it_is_not_changed() -> None:
    old = ProofPageContent.from_json(
        {
            "noticed": "n" * 380,
            "done": [{"title": "T", "text": "t" * 290, "source": None}],
        }
    )
    assert len(old.noticed) == 380 and len(old.done[0].text) == 290  # loads whole
    kept = edit(
        old, noticed="n" * 380, done=[{"index": 0, "title": "T", "text": "t" * 290}], ask="Call me"
    )
    assert len(kept.noticed) == 380
    with pytest.raises(ProofPageError):
        edit(old, noticed="n" * 379)  # changed: the new limit applies


# ------------------------------------------------------------------ the other parts


def test_noticed_is_required_and_changing_it_drops_its_citations() -> None:
    assert PAGE.noticed_sources
    new = edit(PAGE, noticed="Your queue workers fit my work.")
    assert new.noticed == "Your queue workers fit my work." and new.noticed_sources == ()
    assert edit(PAGE, ask="Say hello").noticed_sources == PAGE.noticed_sources
    for bad in ("", "x" * 241):
        with pytest.raises(ProofPageError) as raised:
            edit(PAGE, noticed=bad)
        assert raised.value.field == "noticed"


def test_figures_tech_roles_ask_and_looking_for_can_be_changed_and_emptied() -> None:
    new = edit(
        PAGE,
        figures=[{"value": "9", "label": "services run"}, {"value": "2", "label": "teams led"}],
        shared_tech=["Kafka", "Python", "Kafka"],
        looking_for="Platform engineer",
        ask="Is a call possible this week?",
        open_roles=[{"title": "Platform Engineer", "url": "https://jobs.example/acme/9"}],
    )
    assert [(f.value, f.label) for f in new.figures] == [("9", "services run"), ("2", "teams led")]
    assert new.shared_tech == ("Kafka", "Python")
    assert (new.looking_for, new.ask) == ("Platform engineer", "Is a call possible this week?")
    assert [r.title for r in new.open_roles] == ["Platform Engineer"]
    empty = edit(
        PAGE,
        figures=[],
        shared_tech=[],
        looking_for="",
        ask="",
        open_roles=[],
        record=None,
        links=[],
    )
    assert (empty.figures, empty.shared_tech, empty.looking_for, empty.ask) == ((), (), "", "")
    assert empty.open_roles == () and empty.record is None and empty.links == ()
    assert empty.noticed and empty.done  # these stay


@pytest.mark.parametrize(
    ("parts", "field"),
    [
        ({"figures": [{"value": "1", "label": "a"}] * 3}, "figures"),
        ({"figures": [{"value": "1234567", "label": "a"}]}, "figures[0].value"),
        ({"figures": [{"value": "1", "label": "a" * 49}]}, "figures[0].label"),
        ({"shared_tech": ["t"] * 7}, "shared_tech"),
        ({"shared_tech": ["t" * 25]}, "shared_tech[0]"),
        ({"looking_for": "x" * 101}, "looking_for"),
        ({"ask": "x" * 121}, "ask"),
        (
            {"open_roles": [{"title": "t" * 61, "url": "https://jobs.example/1"}]},
            "open_roles[0].title",
        ),
        ({"open_roles": [{"title": "T", "url": "http://jobs.example/1"}]}, "open_roles[0].url"),
        ({"open_roles": [{"title": "T", "url": "https://jobs.example/1"}] * 3}, "open_roles"),
        ({"record": {"unit": "u" * 25, "items": [{"label": "a", "value": "1"}]}}, "record.unit"),
        (
            {"record": {"unit": "u", "items": [{"label": "a" * 25, "value": "1"}]}},
            "record.items[0].label",
        ),
        (
            {"record": {"unit": "u", "items": [{"label": "a", "value": "1234567"}]}},
            "record.items[0].value",
        ),
        ({"record": {"unit": "u", "items": [{"label": "a", "value": "1"}] * 5}}, "record.items"),
        ({"links": [{"url": "https://a.example", "detail": "d" * 91}]}, "links[0].detail"),
        ({"facts_hidden": ["nonsense"]}, "facts_hidden"),
        ({"ask": "<i>hi</i>"}, "ask"),
        ({"looking_for": "see https://x.example"}, "looking_for"),
    ],
)
def test_limits_and_plain_text_for_the_other_parts(parts: dict[str, Any], field: str) -> None:
    with pytest.raises(ProofPageError) as raised:
        edit(PAGE, **parts)
    assert raised.value.field == field


def test_a_record_can_be_added_by_hand() -> None:
    new = edit(
        SMALL,
        record={
            "unit": "pull requests",
            "items": [{"label": "a-lib", "value": "4"}],
            "source": {"url": "https://mira.example/log"},
        },
    )
    assert new.record is not None and new.record.source is not None
    assert new.record.source.label == "mira.example"
    assert edit(SMALL, record={"unit": "pull requests", "items": []}).record is None


# ------------------------------------------------------------------ the person's own addresses


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://mira.example/writing", True),
        ("https://www.mira.dev/", True),
        ("http://mira.example", False),
        ("https://127.0.0.1/", False),
        ("https://localhost/", False),
        ("https://u:p@mira.example/", False),
        ("https://mira.example:9000/", False),
        ("https://mira.example/" + "a" * 290, False),
        ("javascript:alert(1)", False),
        ("//mira.example", False),
        ("mira.example", False),
    ],
)
def test_the_persons_own_link_table(url: str, ok: bool) -> None:
    parts = {"links": [{"label": "Anything I type", "url": url}]}
    if ok:
        [link] = edit(SMALL, **parts).links
        assert link.url.startswith("https://") and link.label == link.url.split("/")[
            2
        ].removeprefix("www.")
    else:
        with pytest.raises(ProofPageError) as raised:
            edit(SMALL, **parts)
        assert raised.value.field == "links[0].url"


def test_a_link_the_page_already_has_stays_even_if_it_would_not_pass_as_typed() -> None:
    odd = ProofPageContent.from_json(
        {
            "noticed": "n",
            "done": [{"title": "t", "text": "x"}],
            "links": [{"label": "Old", "url": "http://old.example/x"}],
        }
    )
    kept = edit(
        odd, links=[{"label": "Old", "url": "http://old.example/x"}, {"url": "https://new.example"}]
    )
    assert [link.url for link in kept.links] == ["http://old.example/x", "https://new.example"]


def test_links_can_be_reordered_removed_and_given_a_detail() -> None:
    urls = [link.url for link in PAGE.links]
    assert len(urls) >= 2
    new = edit(PAGE, links=[{"url": urls[1], "detail": "My notes"}, {"url": urls[0]}])
    assert [link.url for link in new.links] == [urls[1], urls[0]] and new.links[
        0
    ].detail == "My notes"


# ------------------------------------------------------------------ warnings, not refusals


def test_a_claim_about_the_person_is_a_warning_and_is_kept() -> None:
    new, warnings = apply_edit(
        SMALL, {"noticed": "I'm based in Norway and your queues fit my work."}, PROFILE
    )
    assert "Norway" in new.noticed
    assert [w.field for w in warnings] == ["noticed"] and warnings[0].text


def test_no_warning_for_a_clean_edit_or_an_untouched_part() -> None:
    assert apply_edit(SMALL, {"ask": "Is there a call?"}, PROFILE)[1] == []


# ------------------------------------------------------------------ theirs wins; restore


def stored_after(content: ProofPageContent, old: dict[str, Any]) -> dict[str, Any]:
    return stored_after_edit(old, content)


def test_edited_parts_are_recorded_and_the_engines_version_is_kept_beside() -> None:
    engine = PAGE.to_json()
    new = edit(PAGE, ask="Is there a call?", shared_tech=[])
    assert set(new.edited) == {"ask", "shared_tech"}
    stored = stored_after(new, engine)
    assert stored["generated"]["ask"] == PAGE.ask and stored["ask"] == "Is there a call?"
    again = stored_after(edit(ProofPageContent.from_json(stored), looking_for=""), stored)
    assert again["generated"] == stored["generated"]  # the first engine version stays
    assert set(ProofPageContent.from_json(again).edited) == {"ask", "shared_tech", "looking_for"}


def test_a_rewrite_keeps_edited_and_removed_parts_and_refreshes_the_rest() -> None:
    engine = PAGE.to_json()
    mine = edit(
        PAGE,
        ask="Is there a call?",
        figures=[],
        done=[{"index": 0, "title": "Mine", "text": "My words."}],
    )
    stored = stored_after(mine, engine)
    rewritten = build(rich(), noticed="A fresh observation about your queue workers.").to_json()
    after = ProofPageContent.from_json(stored_after_rewrite(stored, rewritten))
    assert after.ask == "Is there a call?" and after.figures == () and after.done[0].title == "Mine"
    assert after.noticed == "A fresh observation about your queue workers."
    assert set(after.edited) == {"ask", "figures", "done"}
    again = stored_after_rewrite(stored, rewritten)
    assert again["generated"]["noticed"] == "A fresh observation about your queue workers."


def test_a_rewrite_of_an_unedited_page_replaces_it() -> None:
    rewritten = build(rich(), noticed="A fresh observation about your queue workers.").to_json()
    assert stored_after_rewrite(PAGE.to_json(), rewritten) == rewritten
    assert stored_after_rewrite(None, rewritten) == rewritten


def test_restore_brings_back_the_engines_version_and_keeps_a_copy() -> None:
    stored = stored_after(
        edit(PAGE, ask="Is there a call?", done=[{"index": 0, "title": "Mine", "text": "Mine."}]),
        PAGE.to_json(),
    )
    back = stored_restored(stored)
    assert back is not None
    restored = ProofPageContent.from_json(back)
    assert (
        restored.ask == PAGE.ask
        and restored.done[0].title == PAGE.done[0].title
        and restored.edited == ()
    )
    assert back["generated"] == stored["generated"]
    assert stored_restored(PAGE.to_json()) is None  # nothing was ever edited


# ------------------------------------------------------------------ old pages


def test_a_page_stored_in_the_old_shape_loads_with_every_new_part_empty() -> None:
    old = {
        "person": "Mira Test",
        "headline": "Backend engineer",
        "company": "Acme",
        "noticed": "Your team moves jobs to queues.",
        "done": [
            {
                "title": "One",
                "text": "Did it.",
                "source": {"label": "queue", "url": "https://github.com/m/q"},
            }
        ],
        "facts": [{"key": "years", "text": "6 years of experience"}],
        "links": [{"label": "GitHub", "url": "https://github.com/m"}],
        "facts_hidden": [],
    }
    page = ProofPageContent.from_json(old)
    assert page.figures == () and page.record is None and page.looking_for == "" and page.ask == ""
    assert page.done[0].source_kind == "code" and page.done[0].metric is None
    assert page.links[0].detail == "" and page.edited == ()
    edited_page = edit(
        page, ask="Is there a call?", done=[{"index": 0, "title": "One", "text": "Did it better."}]
    )
    assert edited_page.done[0].source is not None and edited_page.ask == "Is there a call?"
