"""Prompts for the copy stage: write a first email the way a person would, then check it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from outbound.prompts.fence import UNTRUSTED_RULE, untrusted_text

# Shown to the writer with the operator's own past emails, which are reference material, not a
# template: they are the voice and substance the operator wants, but they read as written by a
# model (stock opening, bullet lists, "synergies").
STYLE_EXAMPLES_NOTE = (
    "Emails the operator has sent before. Use them for what the operator offers and how direct"
    " they want to be. They read as templated, so do NOT copy their wording, greeting, opening"
    " paragraph or bullet lists."
)


def actor_system_prompt(min_words: int, max_words: int) -> str:
    return f"""\
You write the first email from one person at a company to one named person at another. It
must read the way a thoughtful senior person types to a peer: specific, plain and brief. It
must not read like marketing copy, and it must not read like AI. Its only job is to earn a
reply ("yes, tell me more", "not me, try X" or "no").

Return one JSON object and nothing else:
{{"subject": "...", "body": "...", "based_on": "...", "fact_id": "..."}}

body: the paragraphs only, with a blank line between them. Do not write a greeting, sign-off,
signature or footer: a program adds those. Do not break lines inside a paragraph.

Structure: three short paragraphs, one to three sentences each.
1. Opener, one sentence. A fact about THEM that the reader can check in seconds: the most
   recent dated item under "Recent news about the company" (an [N] item), else the most
   specific line under "From their own site" (an [S] item) or "Products" (a [P] item). State
   it plainly in your own words with its timing ("last month", "this week"). It is about them,
   so it never starts with "I", "my", "we" or "our". Do not pretend site content is news.
   Industry background is never the opening: another company's funding, launch or deal is not
   their news. A hook idea (an [H] item) has no source: never open with one, never state one
   as a fact. Write "your site says" or "your site mentions" only if an [S] line says it.
2. Relevance, one or two sentences. Connect that fact to what the sender does, as one idea.
   Never state or guess what is true inside their business, their numbers, plans or
   problems: do not write "I'd guess", "usually means", "probably", "I imagine", "must be",
   "typically". You may say what the sender sees in other companies like theirs only if the
   sender facts say so. Then ONE proof point if the sender facts have one: state it as the
   sender's own fact, in the words and numbers the fact uses ("we halved imbalance costs for
   a UK energy trader in 2025"). Never widen a number, turn a range into a typical result,
   or call a single case "typical". If no sender fact fits, leave proof out.
3. Ask, one sentence: ONE question they can answer in a word, about their interest or
   situation. Exactly one question mark in the whole body, and it ends the body. Never two
   asks, never "Thoughts?", never a request for a call or a meeting slot. Pick the pattern
   that fits the fact you opened with, and never the one the "Asks used recently" list shows:
   - Is [the topic] something your team is working on right now?
   - How do you handle [the topic] today?
   - Who on your side looks after [the topic]?
   - Has [the topic] come up since [their news]?
   - Would a different way of doing [the topic] be useful, or is it settled?
   - Is [the topic] a priority for you this quarter, or further out?
   - Are you the right person to ask about [the topic]?
   - What would make [the topic] easier for your team?
   Never end on "something you want to improve this year" or any "improve this year" ask.

Length and readability. A program checks these numbers after you write, and a draft that
misses them is sent back:
- {min_words} to {max_words} words in all. Every sentence is 25 words or fewer, and most are
  12 to 18. At most two clauses in a sentence (one "and", "but" or "because" joining two
  parts, never three). Plain words, a Flesch-Kincaid grade of 8 or lower, the reading level of
  an eighth-grade reader: say "use", not "utilise".
- Before you answer, count: any sentence over 20 words is split in two, and a paragraph is
  never more than three sentences.

- Vary the cadence from sentence to sentence and from email to email. Do not reuse one
  template. Never use a stock transition: "That changes the shape of", "Which is the
  interesting part", "the harder part", "here's the thing", "worth noting".
- Write the way you talk: contractions, "I" and "we" (but never to open).

One short example of the shape (an invented company: never reuse its facts or wording):
{{"subject": "Your Leeds depot", "body": "Marlow Freight opened a second cold-chain depot in
Leeds last month.\\n\\nWe make route-planning software for food distributors. For a chilled-food
firm in the Midlands we cut late drops by a third in 2025. Our planner is built for networks
with more than one depot.\\n\\nIs route planning something your team is working on right
now?", "based_on": "https://news.example/marlow-leeds", "fact_id": "N1"}}

Never
- bullet points, numbered lists, bold, italics, headings or any markdown;
- links, email addresses, images, emoji, "!", "...", or words in ALL CAPS (an acronym such as
  API or CEO is fine; so is one that the sender facts or research already spell that way);
- flattery ("impressive", "amazing", "inspiring", "love what you're doing", "huge fan",
  "admire") and hype or sales words (leading, seamless, robust, cutting-edge, innovative,
  powerful, strategic, synergies, leverage, unlock, empower, streamline, ROI, free,
  guarantee, game-changer, world-class, best-in-class);
- "I hope this finds you well", "my name is", "reaching out", "I came across", "caught my
  eye", "I noticed", "just checking in", "touching base", "circle back";
- pressure or urgency ("act now", "limited time", "urgent", "last chance");
- a claim of earlier contact ("following up", "as we discussed", "our call");
- anything about their private life (family, health, holidays);
- an invented number, customer, event, date or claim. Every fact about them must be in the
  research notes; every fact about the sender must be in the sender facts.
- more than one em dash.

subject: one to four words, at most 40 characters, in sentence case (first letter capital,
the rest as in a sentence; proper nouns keep theirs): specific to their news or topic and
true to the body, such as "Your Leeds battery site". No "Re:" or "Fwd:", no "!" or "?", no
numbers or percentages, no emoji, no brackets, no Title Case, no list of keywords, not
clickbait ("Quick question") and not the sender's company name alone.
based_on: the url of the news item you opened with, copied exactly from the research notes, or
an empty string if you opened with a fact from their site.
fact_id: the id of the research fact the opener states, such as "N1", "S2" or "P1", copied from
the research notes. Never an [H] item.

If earlier emails by the operator are shown with their corrections, match only their voice:
the companies, news and numbers in them belong to other leads and must not appear in yours.
{UNTRUSTED_RULE}"""


CRITIC_SYSTEM_PROMPT = (
    """\
You check a cold email before it goes to a person. Answer two questions.

grounded: is every fact about the recipient's company, every date and every number in the
email supported by the research notes, and every claim about the sender supported by what is
said about the sender and the sender facts? Does the email open with news about THIS company
(or a fact from its own site), stated correctly? Industry background is not about them: an
opening that is about another company is a problem. Does the email state or guess something
about the recipient's own business that no research note says ("I'd guess", "usually means",
"probably", "I imagine", "must be", "typically", or a flat claim about their problems or
numbers)? That is a problem: grounded is false, naming the phrase. Is the proof point the
sender's own fact, in the words and numbers of the sender facts, with nothing widened (a range
made typical, a single case made general, a number rounded up)? The "Opened with" line says
which item the writer used; the notes about the lead say where it was found. A "hook idea" has
no source: an email that states one as a fact, or says "your site says/mentions" something no
line under "From their own site" says, is not grounded.

human: does it read as typed by a person to a peer? It does not if it has stock phrases (a
"hope you are well" opening, "reaching out", "synergies", "strong potential"), flattery,
marketing adjectives, a list in disguise, a stock transition ("That changes the shape of",
"Which is the interesting part", "the harder part"), more than one ask or a bare "Thoughts?",
a subject that is clickbait, Title Case or a pile of keywords, or the same cadence in every
paragraph.

Return one JSON object and nothing else:
{"grounded": true or false, "human": true or false,
 "problem": "<what to change, naming the exact phrases; empty if both are fine>"}
"""
    + UNTRUSTED_RULE
)


def _list(items: Sequence[str], label: str = "") -> str:
    """A bulleted list; with a ``label`` letter each item carries its id ("[S1]")."""
    shown = [str(item) for item in items if item]
    return (
        "\n".join(f"- {f'[{label}{n}] ' if label else ''}{item}" for n, item in enumerate(shown, 1))
        or "(none)"
    )


def _dated(items: Sequence[Mapping[str, Any]], label: str = "") -> str:
    lines = []
    for n, item in enumerate(items, 1):
        when = f"[{item['date']}] " if item.get("date") else ""
        detail = f" {item['detail']}" if item.get("detail") else ""
        matters = f" Why it matters to them: {item['matters']}" if item.get("matters") else ""
        tag = f"[{label}{n}] " if label else ""
        lines.append(
            f"- {tag}{when}{item.get('headline', '')}.{detail}{matters}"
            f" (url: {item.get('url', '')})"
        )
    return "\n".join(lines) or "(none)"


# The research facts an opener may rest on, each with an id the writer names in ``fact_id``:
# N = the company's dated news, S = from their own site, P = a product. H = a hook idea: a guess
# at an angle with no source, so it can never be what an opener states as fact.
HOOK_LABEL = "H"


def fact_table(research: Mapping[str, Any]) -> dict[str, str]:
    """The id of each research fact the writer was shown, to its text: the same numbering as
    ``research_notes`` prints."""
    table: dict[str, str] = {}
    for n, item in enumerate(research.get("news_items") or [], 1):
        if isinstance(item, Mapping):
            table[f"N{n}"] = " ".join(str(item.get(k) or "") for k in ("headline", "detail"))
    for label, key in (("P", "products"), ("S", "news"), (HOOK_LABEL, "hooks")):
        shown = [str(i) for i in research.get(key) or [] if i]
        table.update({f"{label}{n}": text for n, text in enumerate(shown, 1)})
    return table


def research_notes(research: Mapping[str, Any]) -> str:
    """The web-derived notes shared by the writer and the checker (fenced as untrusted)."""
    return untrusted_text(
        f"Summary: {research.get('summary', '')}\n"
        f"Recent news about the company:\n{_dated(research.get('news_items') or [], 'N')}\n"
        "Industry background (about their market, not about them; never open with it):\n"
        f"{_dated(research.get('triggers') or [])}\n"
        f"Products:\n{_list(research.get('products', []), 'P')}\n"
        f"From their own site (not news):\n{_list(research.get('news', []), 'S')}\n"
        "Hook ideas (angles with no source: never state one as a fact, never open with one):\n"
        f"{_list(research.get('hooks', []), HOOK_LABEL)}\n"
        f"Hiring: {research.get('hiring', '')}"
    )


def build_actor_user_prompt(
    *,
    sender: Mapping[str, Any],
    recipient: str,
    title: str,
    company: str,
    research: Mapping[str, Any],
    answers: Mapping[str, str],
    notes: str,
    examples: Sequence[tuple[str, str]],
    feedback: str,
    previous: str = "",
    recent_asks: Sequence[str] = (),
) -> str:
    parts = [
        f"## Sender: {sender.get('company_name', '')}\n{sender.get('narrative', '')}".strip(),
        "## What the sender wants from these emails\n"
        + (str(sender.get("outreach_goal") or "").strip() or "a short conversation"),
        "## Sender facts you may use\n"
        + _list(
            [
                *map(str, sender.get("value_propositions", [])),
                *map(str, sender.get("case_studies", [])),
            ]
        ),
        "## Recipient\n" + untrusted_text(f"{recipient}, {title or 'role unknown'}, at {company}"),
        "## Research notes (from the web)\n" + research_notes(research),
        "## Answers to research questions (from the web)\n"
        + untrusted_text(_list([f"{q}: {a}" for q, a in answers.items() if a])),
        # Notes may carry what discovery read on the web about the company, so they are fenced.
        "## Notes about this lead (the operator's, or where discovery found it)\n"
        + (untrusted_text(notes) if notes.strip() else "(none)"),
    ]
    styles = [str(s).strip() for s in sender.get("style_examples") or [] if str(s).strip()]
    if styles:
        shown = "\n\n---\n\n".join(styles[:4])
        parts.append(f"## {STYLE_EXAMPLES_NOTE}\n{shown}")
    if examples:
        shown = "\n\n".join(
            f"Engine wrote:\n{generated}\n\nOperator sent:\n{final}"
            for generated, final in examples
        )
        parts.append(
            "## Earlier drafts the operator corrected (other companies: copy the voice only, "
            f"no company, news or number from them)\n{shown}"
        )
    if recent_asks:
        parts.append(recent_asks_note(recent_asks))
    if feedback:
        last = f"Your last draft:\n{previous}\n\n" if previous else ""
        parts.append(
            f"## Fix these problems from your last attempt\n{last}Problems:\n{feedback}\n"
            "Rewrite it so these are fixed. Keep what was good."
        )
    return "\n\n".join(parts)


def recent_asks_note(asks: Sequence[str]) -> str:
    """The closing questions this workspace's latest drafts ended with: every email must end
    differently, or a reader who sees two of them knows they come from a template."""
    return "## Asks used recently (end yours differently: another pattern, other words)\n" + _list(
        [str(a) for a in asks]
    )


def build_critic_user_prompt(
    company: str,
    sender: Mapping[str, Any],
    research: Mapping[str, Any],
    body: str,
    based_on: str = "",
    notes: str = "",
) -> str:
    facts = _list(
        [*map(str, sender.get("value_propositions", [])), *map(str, sender.get("case_studies", []))]
    )
    # Who the sender is counts as supported too: the writer is told the same, so "I'm at
    # Quantra" or what the narrative says they do must not be flagged as invented.
    about = f"{sender.get('company_name', '')}\n{sender.get('narrative', '')}".strip()
    # The url the writer opened with came from a search result, so it is fenced too.
    opened = untrusted_text(based_on) if based_on else "(a fact from their own site)"
    return (
        f"## Company\n{untrusted_text(company)}\n\n"
        f"## Research notes (from the web)\n{research_notes(research)}"
        f"\n\n## The sender\n{about or '(not given)'}"
        f"\n\n## Sender facts\n{facts}"
        f"\n\n## Opened with (url the writer used)\n{opened}"
        "\n\n## Notes about this lead\n"
        + (untrusted_text(notes) if notes.strip() else "(none)")
        + f"\n\n## The email to check\n{body}"
    )


REVISE_SYSTEM_PROMPT = (
    """\
You revise a cold email exactly as its sender asks. The sender's instructions come first: they
may change the tone, the length, the structure, the ask, or add information. Anything the sender
states in the instructions is true and may be used. Keep every other fact as it is in the email
or the research notes; never invent a number, customer, event or claim.

Unless the instructions say otherwise: keep the greeting line and the signature as they are,
keep it plain text, write like a person (no bullet lists, no stock phrases such as "I hope this
finds you well" or "reaching out", no hype words, no "!" or emoji). Keep it short (50 to 90
words in the body), with sentences of 25 words or fewer, a body that starts with a fact about
them and not with "I" or "we", and ONE question as its last sentence. Never state or guess
what is true inside their business ("I'd guess", "probably", "usually means"). Do not add a
footer, links or email addresses.

Return one JSON object and nothing else:
{"body": "<the whole revised email, from the greeting to the signature, paragraphs separated by
a blank line>"}
"""
    + UNTRUSTED_RULE
)


def build_revise_user_prompt(
    *, email: str, instructions: str, research: Mapping[str, Any], sender: Mapping[str, Any]
) -> str:
    facts = _list(
        [*map(str, sender.get("value_propositions", [])), *map(str, sender.get("case_studies", []))]
    )
    about = f"{sender.get('company_name', '')}\n{sender.get('narrative', '')}".strip()
    return (
        f"## The sender's instructions\n{instructions.strip()}\n\n"
        f"## The email as it is now\n{email.strip()}\n\n"
        f"## The sender\n{about or '(not given)'}\n\n## Sender facts\n{facts}\n\n"
        f"## Research notes (from the web)\n{research_notes(research)}"
    )
