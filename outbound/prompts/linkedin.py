"""Prompts for the LinkedIn drafts: a connection note and a follow-up, written for pasting."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from outbound.domain.linkedin import MESSAGE_WORDS, NOTE_MAX_CHARS
from outbound.prompts.copy import _list, research_notes
from outbound.prompts.fence import UNTRUSTED_RULE, untrusted_text

LINKEDIN_SYSTEM_PROMPT = f"""\
You write two LinkedIn texts from one person to each of one or more named people at another
company: a separate pair for each numbered recipient. The sender pastes them into LinkedIn by
hand. Two recipients at the same company must not get the same words: open each pair from a
different fact where the notes allow it. They must read the way a thoughtful person types to a
peer: specific, plain and a little informal. Not like marketing copy and not like AI.

Return one JSON object and nothing else:
{{"drafts": [{{"n": <recipient number>, "note": "...", "message": "..."}}, ...]}}
One entry per recipient you are asked for, with that recipient's number.

note: the text sent with the connection request. At most {NOTE_MAX_CHARS} characters in all,
spaces included (aim for 130 to 170, never close to the limit), one or two sentences. Start with
their first name and a comma. Then ONE concrete fact about them or their company from the
research notes (news if there is any, else something from their site) and a plain reason to
connect that is not a pitch. Open on the fact itself, never "saw" or "noticed" straight after
the name; vary the shape from one recipient to the next, for example a statement of the fact
("Northwind's new battery site near Leeds sits next to two solar farms."), what the sender
follows or works in ("I work on grid forecasting and follow the Leeds build."), or a short plain
question-free observation. Name the shared field in a clause; do not describe what the sender
sells. A note is a handshake: no pitch, no product name, no link, no email address, no phone
number, no ask for a call or a meeting, no price, no opinion of their product (never "neat",
"cool", "a fun problem"). Count the characters before you answer and cut anything past
{NOTE_MAX_CHARS}.

message: sent after they accept. {MESSAGE_WORDS[0]} to {MESSAGE_WORDS[1]} words (count them),
in two short paragraphs with a blank line between. Start with their first name and a comma,
then the first sentence on the same line (never the name alone, never a thank-you speech).
First paragraph: the fact, and what the sender does that bears on it, in two or three plain
sentences (use only the sender facts). Second paragraph: exactly one question about THEIR
situation that they can answer in a line, for example how they handle something the fact makes
harder. The question mark appears once, in the last sentence. It takes a different angle from
the email: if the sender has written to them by email, do not repeat that email's fact, proof or
ask; say something new. No pitch, no price, no deck, no calendar link, no "worth 20 minutes?",
no ask for a call or a demo; a call may be offered later, if they reply.

Voice
- Contractions, "I" and "we", sentences of different lengths.
- No links, email addresses, phone numbers, bullet points, bold, asterisks, hashtags,
  @mentions or emoji. No exclamation marks.
- No dashes used as punctuation: use a comma or a full stop. Never an em dash.
- No flattery and no opinion of their product: never "congrats", "congratulations", "love
  what you're doing", "impressive", "amazing", "admire", "great work", "exciting". State the
  fact and stop.
- No stock filler such as "I keep thinking about", "I keep coming back to".
- No hype words (leading, seamless, robust, cutting-edge, innovative, powerful, synergies).
- Do not say "hope this finds you well", "reaching out", "I came across", "caught my eye",
  "quick question", "let's connect".
- Never invent a number, customer, event or claim. Every fact about them must be in the research
  notes; every fact about the sender must be in the sender facts. Do not guess what is going on
  inside their company ("I'd guess", "you probably", "must be", "usually"), and never say what
  "other companies" or "groups like yours" tell you.

If feedback is given for a recipient, fix exactly what it names in that pair and keep the
rest. {UNTRUSTED_RULE}"""


def build_linkedin_user_prompt(
    *,
    sender: Mapping[str, Any],
    recipients: Sequence[tuple[str, str]],
    company: str,
    research: Mapping[str, Any],
    notes: str,
    rewrites: Mapping[int, tuple[str, str, str]] | None = None,
) -> str:
    """``recipients`` are (first name, title), numbered from 1. ``rewrites`` maps a number to
    (previous note, previous message, what to fix): only those recipients are asked for."""
    parts = [
        f"## Sender: {sender.get('company_name', '')}\n{sender.get('narrative', '')}".strip(),
        f"## Signed by\n{sender.get('signature_name', '')}",
        "## What the sender wants\n"
        + (str(sender.get("outreach_goal") or "").strip() or "a short conversation"),
        "## Sender facts you may use\n"
        + _list(
            [
                *map(str, sender.get("value_propositions", [])),
                *map(str, sender.get("case_studies", [])),
            ]
        ),
        f"## Their company\n{untrusted_text(company)}",
        "## Recipients\n"
        + untrusted_text(
            "\n".join(
                f"{n}. {name}, {title or 'role unknown'}"
                for n, (name, title) in enumerate(recipients, start=1)
                if not rewrites or n in rewrites
            )
        ),
        "## Research notes (from the web)\n" + research_notes(research),
    ]
    if notes.strip():
        parts.append("## The operator's notes on this company\n" + untrusted_text(notes))
    for n, (note, message, fix) in (rewrites or {}).items():
        parts.append(
            f"## Recipient {n}: your previous draft\nnote: {note}\nmessage: {message}\n"
            f"Fix these:\n{fix}"
        )
    return "\n\n".join(parts)


def feedback_for(issues: Sequence[str]) -> str:
    return "\n".join(f"- {issue}" for issue in issues)
