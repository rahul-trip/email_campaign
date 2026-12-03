"""The prompts that write a job seeker's proof-of-work page (phase 6j, step S4): why this
engineer fits this company, on a public page the note links to.

One call writes the two parts a model writes (``noticed`` and ``done``); one call checks them
against the sources; a failed check allows one rewrite. Facts and links on the page are built by
code and never asked of a model. Everything that came from outside (the company's research, the
person's GitHub repositories) is fenced.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from outbound.domain.proof_grounding import relevant_parts, words
from outbound.domain.proof_page import (
    MAX_DID,
    MAX_DONE,
    MAX_FIGURE_LABEL,
    MAX_FIGURE_VALUE,
    MAX_MATCH,
    MAX_NOTICED,
    MAX_PROBLEM,
    MAX_RECORD,
    MAX_TEXT,
    MAX_TITLE,
    MAX_TRADEOFF,
    Fact,
    Option,
    ProofPageContent,
)
from outbound.domain.proof_rich import research_items, research_text
from outbound.prompts.fence import UNTRUSTED_RULE, untrusted_text
from outbound.prompts.seeker import person_text, seeker_notes

PROOF_WRITER_SYSTEM_PROMPT = f"""\
You write a short public page from one engineer to the company that may hire them: what the
engineer noticed about what the company builds, and where the engineer has done something
similar. The company reads it after the engineer's short note. It must read the way an engineer
writes to a peer: plain, specific, a little informal. It is not a cover letter and not praise.

Return one JSON object and nothing else:
{{"noticed": "<one or two sentences>", "noticed_sources": [<numbers of research items>],
"figures": [{{"value": "<short>", "label": "<what it counts>", "source": <number or null>}}],
"done": [{{"title": "<short title>", "text": "<what the engineer did>", "source": <number or null>,
"match": "<what the company builds that this relates to>",
"metric": {{"value": "<number>", "label": "<what it measures, with its scope>"}} or null,
"how": {{"problem": "...", "did": "...", "tradeoff": "..."}} or null}}],
"record": {{"unit": "<what is counted>", "source": <number>,
"items": [{{"label": "<project>", "value": "<count>"}}]}} or null}}

noticed: one or two TRUE sentences, at most {MAX_NOTICED} characters in all, that connect what THEY
build or how they build it to the engineer's own work. It is not a description of their product
read back to them. Take it from the research notes only: a product, a technical choice their
pages or news show, a problem their product plainly has to solve. State it in your own words as
a fact. Never criticise their product and never say how it could be better.
noticed_sources: the numbers (from "Research items") of at most two items the observation rests
on; an empty list when none does.

figures: at most three short numbers about the engineer (value at most {MAX_FIGURE_VALUE}
characters, label at most {MAX_FIGURE_LABEL}), each copied from one numbered source, or from the
engineer's profile or résumé with source null, with the scope the text gives it. Never the years of
experience (code adds them). No figure is better than an invented one.

done: one to {MAX_DONE} things the ENGINEER has done that bear on what you noticed, taken only
from "The engineer", "Their résumé" and "Sources". Per item:
title: at most {MAX_TITLE} characters, plain words, no marketing. text: what they did, in plain
sentences, at most {MAX_TEXT} characters. Say what was done and nothing about why it matters: no
sentence such as "That is the layer where..." or "Matches an API that...". The reader can tell.
source: the number of the source the item is about, only when that source (a repository, or the
engineer's website when its text says it) shows THIS item; otherwise null. A job at an earlier
employer has no source, so its source is null. Prefer items a source shows. One concrete thing
beats a list.
match: at most {MAX_MATCH} characters, what the company builds that this work relates to, in
words the research notes use; null or empty when you cannot say it from them.
metric: ONE number about THIS item, copied with its exact scope from the text it came from ("14
merged PRs in queue-workers" is {{"value": "14", "label": "merged pull requests in queue-workers"}};
never wider, never moved to another project or employer, never added to another count). Digits as
the text writes them. Null when no text gives one. Relevance first: a big number about unrelated
work is not used. If the profile and a source give different numbers for the same thing, the
profile's is the one.
how: three short parts, each optional: problem (at most {MAX_PROBLEM} characters: what was hard),
did (at most {MAX_DID}: what the engineer did about it) and tradeoff (at most {MAX_TRADEOFF}: what
was given up or left open), only from the text, in plain sentences; null when the text gives none.

record: counts per project exactly as ONE numbered source states them (for example merged pull
requests per repository), at most {MAX_RECORD} items, with a short unit. Never add counts up,
never mix two sources, never a count the source does not give; null when no source lists counts.

If the research notes do not support ONE true observation about what they build, or the engineer
has nothing that bears on it, return {{"noticed": "", "done": []}}. An empty page is a good
answer: a weak page is worse than none. Leave out any part you cannot ground.

Never
- an invented number, metric, employer, project, date or event;
- a claim about the engineer that is not in "The engineer", "Their résumé" or "Sources", or about
  the company that is not in the research notes;
- where the engineer is, or a time zone, language, work permit, visa, age, gender or
  nationality, unless "The engineer" says it. A name or an employer says nothing about any of
  them;
- the word "verified", "verify" or any claim that someone has checked something;
- a link or address of any kind, markup, markdown, bullet points, bold or emoji: plain sentences
  only;
- flattery ("impressive", "admire", "love what you do"), "passionate", or hype words.

If feedback is given, fix exactly what it names and keep the rest.
{UNTRUSTED_RULE}"""

PROOF_CRITIC_SYSTEM_PROMPT = (
    f"""\
You check a short public page from an engineer to a company before it is shown to the engineer.
It has one observation about the company ("noticed"), one to {MAX_DONE} things the engineer has
done ("done", each possibly with a match line, a metric and a how), and possibly figures and a
record of counts. Answer three questions.

grounded: is the observation supported by the research notes, and is every claim about what the
engineer did in "The engineer" or "Sources"? A claim that goes beyond them is a problem, and so
is any statement about where the engineer is, or their language, permit, age, gender or
nationality, that "The engineer" does not give. A source number that does not match what the
item says is a different matter: report it in "bad_sources", not as a false claim.

respectful: does the page avoid criticising their product, saying how it could be better, or
flattering them?

no_invented_numbers: is every number, date, count, employer and project in the page in the
notes, the profile, the résumé or the sources? A metric or a count with a wider scope than its
text gives it, or moved to another project, is a problem.

Return one JSON object and nothing else:
{{"grounded": true or false, "respectful": true or false, "no_invented_numbers": true or false,
 "bad_sources": [<the number of each item (from 1) whose source does not show it>],
 "problem": "<what to change, naming the exact phrases; empty if all three are fine>"}}
An item whose source does not show it, when the item itself is true, is listed in "bad_sources"
and is not a reason to make "grounded" false.
"""
    + UNTRUSTED_RULE
)


def _sources(options: Sequence[Option]) -> str:
    """What an item may cite: repositories, and a website with text. The general GitHub and
    LinkedIn links are on the page but are no evidence for one item, so they are not offered."""
    return (
        "\n".join(
            f"{o.n}. {o.label}{' (repository)' if o.repo else ''}"
            + (f": {o.detail}" if o.detail else "")
            for o in options
            if o.cite
        )
        or "(none)"
    )


def _page_text(noticed: str, done: Sequence[tuple[str, str, Any]]) -> str:
    items = "\n".join(
        f"{n}. {title}: {text} (source: {source if source else 'none'})"
        for n, (title, text, source) in enumerate(done, start=1)
    )
    return f"Noticed: {noticed}\nDone:\n{items or '(nothing)'}"


def page_text_of(content: ProofPageContent) -> str:
    """The page as it will show, for the checker: only what survived the code's checks."""
    lines = [f"Noticed: {content.noticed}"]
    if content.figures:
        lines.append("Figures: " + "; ".join(f"{f.value} {f.label}" for f in content.figures))
    lines.append("Done:")
    for n, d in enumerate(content.done, start=1):
        lines.append(f"{n}. {d.title}: {d.text} (source: {d.source.label if d.source else 'none'})")
        if d.match:
            lines.append(f"   Relates to: {d.match}")
        if d.metric:
            lines.append(f"   Metric: {d.metric.value} {d.metric.label}")
        if d.how:
            lines.append(
                f"   How: problem: {d.how.problem} | did: {d.how.did} | trade-off: {d.how.tradeoff}"
            )
    if content.record:
        lines.append(
            f"Record ({content.record.unit}): "
            + "; ".join(f"{i.label} {i.value}" for i in content.record.items)
        )
    return "\n".join(lines)


def _research_items(research: Mapping[str, Any]) -> str:
    return (
        "\n".join(
            f"{i.n}. {i.headline or 'a page of their site'} ({i.text})"
            for i in research_items(research)
        )
        or "(none)"
    )


def _fit(research: Mapping[str, Any]) -> str:
    """What research found that matches the brief: the criteria it judged met, with evidence."""
    q = research.get("qualification")
    rows = q.get("criteria") if isinstance(q, Mapping) else None
    return "\n".join(
        f"- {c.get('criterion', '')}: {c.get('evidence', '')}"
        for c in rows or []
        if isinstance(c, Mapping) and c.get("verdict") == "met" and c.get("evidence")
    )


def _own_parts(
    options: Sequence[Option], resumes: Sequence[str], research: Mapping[str, Any]
) -> tuple[str, str]:
    """The relevant parts (not the whole) of the person's websites and résumé."""
    terms = words(research_text(research))
    sites = "\n".join(
        f"{o.n}. {o.label}: {relevant_parts(o.text, terms, 1500)}"
        for o in options
        if o.cite and not o.repo and o.text
    )
    resume = "\n".join(relevant_parts(r, terms, 2500) for r in resumes)
    return sites, resume


def _github(facts: Sequence[Fact]) -> str:
    return "; ".join(f.text for f in facts if f.key.startswith("github"))


def _person(profile: Mapping[str, Any]) -> str:
    goal = str(profile.get("outreach_goal") or "").strip()
    return person_text(profile) + (f"\nWhat they ask for: {goal}" if goal else "")


def build_proof_writer_user_prompt(
    *,
    profile: Mapping[str, Any],
    options: Sequence[Option],
    company: str,
    research: Mapping[str, Any],
    feedback: str = "",
    previous: str = "",
    resumes: Sequence[str] = (),
    facts: Sequence[Fact] = (),
) -> str:
    sites, resume = _own_parts(options, resumes, research)
    parts = [
        f"## The engineer\n{untrusted_text(_person(profile))}",
        f"## Sources (cite by number)\n{untrusted_text(_sources(options))}",
        f"## Company\n{company}",
        f"## Research notes (from the web)\n{seeker_notes(research)}",
        f"## Research items (cite by number in noticed_sources)\n"
        f"{untrusted_text(_research_items(research))}",
    ]
    if sites:
        parts.append(f"## Relevant parts of their websites\n{untrusted_text(sites)}")
    if resume:
        parts.append(f"## Their résumé (relevant parts; source null)\n{untrusted_text(resume)}")
    if github := _github(facts):
        parts.append(f"## GitHub\n{untrusted_text(github)}")
    if fit := _fit(research):
        parts.append(
            f"## Why they suit the engineer (read from their pages)\n{untrusted_text(fit)}"
        )
    if feedback:
        parts.append(
            f"## Fix these problems from your last attempt\nYour last page:\n{previous}\n\n"
            f"Problems:\n{feedback}"
        )
    return "\n\n".join(parts)


def build_proof_critic_user_prompt(
    *,
    profile: Mapping[str, Any],
    options: Sequence[Option],
    company: str,
    research: Mapping[str, Any],
    noticed: str = "",
    done: Sequence[tuple[str, str, Any]] = (),
    content: ProofPageContent | None = None,
    resumes: Sequence[str] = (),
) -> str:
    sites, resume = _own_parts(options, resumes, research)
    own = (f"\n\n## Their websites (relevant parts)\n{untrusted_text(sites)}" if sites else "") + (
        f"\n\n## Their résumé (relevant parts)\n{untrusted_text(resume)}" if resume else ""
    )
    page = page_text_of(content) if content is not None else _page_text(noticed, done)
    return (
        f"## The engineer\n{untrusted_text(_person(profile))}\n\n"
        f"## Sources\n{untrusted_text(_sources(options))}\n\n"
        f"## Company\n{company}\n\n"
        f"## Research notes (from the web)\n{seeker_notes(research)}{own}\n\n"
        f"## The page to check\n{page}"
    )
