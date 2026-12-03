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

from outbound.domain.proof_page import MAX_DONE, MAX_NOTICED, MAX_TEXT, MAX_TITLE, Option
from outbound.prompts.fence import UNTRUSTED_RULE, untrusted_text
from outbound.prompts.seeker import person_text, seeker_notes

PROOF_WRITER_SYSTEM_PROMPT = f"""\
You write a short public page from one engineer to the company that may hire them: what the
engineer noticed about what the company builds, and where the engineer has done something
similar. The company reads it after the engineer's short note. It must read the way an engineer
writes to a peer: plain, specific, a little informal. It is not a cover letter and not praise.

Return one JSON object and nothing else:
{{"noticed": "<one observation>",
"done": [{{"title": "<short title>", "text": "<what the engineer did>",
"source": <number or null>}}]}}

noticed: ONE true, specific observation about what THEY build or how they build it, from the
research notes only: a product, a technical choice their pages or news show, a problem their
product plainly has to solve. State it in your own words as a fact, at most {MAX_NOTICED}
characters. Never criticise their product and never say how it could be better.

done: one to {MAX_DONE} things the ENGINEER has done that bear on what you noticed, taken only
from "The engineer" (things they have done, skills, years) and "Sources" (their repositories).
title: at most {MAX_TITLE} characters, plain words, no marketing. text: what they did, in plain
sentences, at most {MAX_TEXT} characters. Say what was done and nothing about why it matters:
no sentence such as "That is the layer where..." or "Matches an API that...". The reader can
tell. source: the number of the source the item is about, only when that source (a repository, or
the engineer's website when its text says it) shows THIS item; otherwise null. A job at an
earlier employer has no source, so its source is null. Prefer items a source shows. One concrete
thing beats a list.

If the research notes do not support ONE true observation about what they build, or the engineer
has nothing that bears on it, return {{"noticed": "", "done": []}}. An empty page is a good
answer: a weak page is worse than none.

Never
- an invented number, metric, employer, project, date or event;
- a claim about the engineer that is not in "The engineer" or "Sources", or about the company
  that is not in the research notes;
- where the engineer is, or a time zone, language, work permit, visa, age, gender or
  nationality, unless "The engineer" says it. A name or an employer says nothing about any of
  them;
- the word "verified", "verify" or any claim that someone has checked something;
- a link or address of any kind, markup, bullet points, bold or emoji: plain sentences only;
- flattery ("impressive", "admire", "love what you do"), "passionate", or hype words.

If feedback is given, fix exactly what it names and keep the rest.
{UNTRUSTED_RULE}"""

PROOF_CRITIC_SYSTEM_PROMPT = (
    f"""\
You check a short public page from an engineer to a company before it is shown to the engineer.
It has one observation about the company ("noticed") and one to {MAX_DONE} things the engineer has
done ("done"). Answer three questions.

grounded: is the observation supported by the research notes, and is every claim about what the
engineer did in "The engineer" or "Sources"? A claim that goes beyond them is a problem, and so
is any statement about where the engineer is, or their language, permit, age, gender or
nationality, that "The engineer" does not give. A source number that does not match what the
item says is a different matter: report it in "bad_sources", not as a false claim.

respectful: does the page avoid criticising their product, saying how it could be better, or
flattering them?

no_invented_numbers: is every number, date, count, employer and project in the page in the
notes, the profile or the sources?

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


def build_proof_writer_user_prompt(
    *,
    profile: Mapping[str, Any],
    options: Sequence[Option],
    company: str,
    research: Mapping[str, Any],
    feedback: str = "",
    previous: str = "",
) -> str:
    parts = [
        f"## The engineer\n{untrusted_text(person_text(profile))}",
        f"## Sources (cite by number)\n{untrusted_text(_sources(options))}",
        f"## Company\n{company}",
        f"## Research notes (from the web)\n{seeker_notes(research)}",
    ]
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
    noticed: str,
    done: Sequence[tuple[str, str, Any]],
) -> str:
    return (
        f"## The engineer\n{untrusted_text(person_text(profile))}\n\n"
        f"## Sources\n{untrusted_text(_sources(options))}\n\n"
        f"## Company\n{company}\n\n"
        f"## Research notes (from the web)\n{seeker_notes(research)}\n\n"
        f"## The page to check\n{_page_text(noticed, done)}"
    )
