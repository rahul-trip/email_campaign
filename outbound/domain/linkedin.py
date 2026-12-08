"""Checking a LinkedIn connection note and first message. Pure; no I/O.

The operator pastes these into LinkedIn by hand, so the limits are LinkedIn's and the voice is a
person's: a free account's connection note is 200 characters at most, and a message that reads
as a template, a link or an email's wording gets ignored. Every rule here is one of the
LinkedIn rules of the message standard (``docs/technical/guides/message-standard.md``).
"""

from __future__ import annotations

import re

from outbound.domain.copy_lint import (
    BANNED_PHRASES,
    JOB_SEEKER_PHRASES,
    count_words,
    peer_ask_problem,
    sentences_of,
)
from outbound.domain.enums import Track

NOTE_MAX_CHARS = 200  # what a free LinkedIn account allows with a connection request
MESSAGE_WORDS = (40, 90)  # first message after they accept
MIN_SHORT_NOTE_CHARS = 60  # a cut note shorter than this is not a note
MESSAGE_MAX_CHARS = 700  # a phone screen: the message never gets near this when 90 words
MESSAGE_PARAGRAPHS = (2, 3)  # short paragraphs, one line break between

_LINK = re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(?:com|io|co|net|org|ai|uk|de)\b", re.IGNORECASE)
_PLACEHOLDER = re.compile(r"\[[^\]]+\]|\{\{|\}\}|<[A-Za-z ]+>")
_EMAIL_WORDS = ("this email", "my email", "unsubscribe", "subject:")
_ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
_EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⬀-⯿️‍←-⇿⌀-⏿]")
_DASH = re.compile(r"[\u2014\u2013]")  # em and en dash: no dash used as punctuation
_MARKDOWN = re.compile(r"\*|`|^\s*#|\s#\w|(?<!\w)_\w[^_\n]*_(?!\w)|^\s*[-•]\s", re.MULTILINE)
_MENTION = re.compile(r"(?<![\w.])@\w")
_PRICE = re.compile(r"[$£€]\s?\d|\bpric(?:e|es|ed|ing)\b|\bdiscount\b", re.IGNORECASE)
# A meeting, a call, a demo or a deck is the second message's job, not the first.
_MEETING = re.compile(
    r"\b(?:demo|deck|calendar|calendly|walkthrough|meeting|meet up|coffee|book a|schedule a)\b"
    r"|\b\d+[- ]?(?:minute|min)s?\s+(?:call|chat|conversation|slot|intro)\b"
    r"|\bworth (?:a |another )?(?:quick |short )?\d+"
    r"|\b(?:a|short|quick|brief|intro)\s+(?:\w+\s+)?(?:call|chat)\b"
    r"|\b(?:hop|jump|get) on a\b|\bworth a (?:quick |short )?(?:look|call|chat)\b",
    re.IGNORECASE,
)
_FIRST_WORD = re.compile(r"^\W*(?:(?:hi|hello|hey)[\s,]+)?([^\W\d_][\w'\u2019-]*)", re.IGNORECASE)

# Flattery and hype are one list in the message standard (§7.6): a text that praises them or
# their product reads as a template.
FLATTERY = (
    "congrats",
    "congratulations",
    "blown away",
    "love what you",
    "huge fan",
    "amazing",
    "incredible",
    "inspiring",
    "inspired by",
    "visionary",
    "rockstar",
    "ninja",
    "guru",
    "impressive",
    "admire",
    "great work",
    "fantastic",
    "awesome",
    "exciting",
    "brilliant",
)
# What is guessed about their insides, or "heard" from others, is a claim the notes never made.
_PRESUMPTION = (
    "i'd guess",
    "i would guess",
    "usually means",
    "probably",
    "i imagine",
    "must be",
    "i bet",
    "i keep hearing",
    "i keep seeing",
    "caught me",
    "i keep thinking",
    "i keep coming back",
    "i keep turning",
)
_LINKEDIN_PHRASES = (
    "i came across your profile",
    "add you to my professional network",
    "let's connect",
    "quick question",
    "would love to",
    "i have an opportunity",
    "just following up",
    "touching base",
    "i hope you're doing well",
    "i hope you are doing well",
    "as per my last",
    "i'd love to",
)


_OPINION = re.compile(
    r"\b(?:neat|cool|clever|elegant|fun problem|product thinking|nice touch)\b", re.IGNORECASE
)
_STOCK_OPENER = re.compile(
    r"^\W*[^\W\d_][\w'\u2019-]*[\s,]+(?:saw|noticed|spotted|congrats)\b", re.I
)


def without_name(text: str, first_name: str) -> str:
    """The text without the first name it starts with (a name such as Sofia is also a place)."""
    name = first_name.strip()
    stripped = text.lstrip()
    if name and stripped.lower().startswith(name.lower()):
        return stripped[len(name) :]
    return text


def _starts_with(text: str, first_name: str) -> bool:
    match = _FIRST_WORD.match(text)
    return match is not None and match.group(1).lower() == first_name.strip().lower()


def _check_text(label: str, text: str, *, seeker: bool) -> list[str]:
    """What is wrong in one text, whichever of the two it is."""
    issues: list[str] = []
    lowered = text.lower().replace("\N{RIGHT SINGLE QUOTATION MARK}", "'")
    if _LINK.search(text) or _ADDRESS.search(text) or _PHONE.search(text):
        issues.append(f"the {label} has a link, an address or a phone number: leave it out")
    if _PLACEHOLDER.search(text):
        issues.append(f"the {label} has a placeholder left in it")
    if _DASH.search(text):
        issues.append(f"the {label} has a dash used as punctuation: use a comma or a full stop")
    if _EMOJI.search(text):
        issues.append(f"the {label} has an emoji: leave it out")
    if "!" in text:
        issues.append(f"the {label} has an exclamation mark: use a full stop")
    if _MARKDOWN.search(text):
        issues.append(f"the {label} has markdown or a hashtag: LinkedIn shows them as symbols")
    if _MENTION.search(text):
        issues.append(f"the {label} has an @mention: leave it out")
    if _PRICE.search(text):
        issues.append(f"the {label} talks about a price: leave it out")
    if _MEETING.search(text):
        issues.append(f"the {label} asks for a call, a meeting or a demo: ask about their work")
    flattery = [p for p in FLATTERY if p in lowered]
    opinion = _OPINION.search(text)
    if opinion:
        flattery.append(opinion.group(0).lower())
    if flattery:
        issues.append(f"the {label} flatters them or their product ({flattery[0]}): say a fact")
    banned: tuple[str, ...] = (*BANNED_PHRASES, *_EMAIL_WORDS, *_LINKEDIN_PHRASES, *_PRESUMPTION)
    if seeker:
        banned = (*banned, *JOB_SEEKER_PHRASES)
    found = [p for p in banned if p in lowered]
    if found:
        issues.append(f"the {label} uses wording that reads as a template: {found[0].strip()}")
    return issues


def lint_linkedin(
    note: str,
    message: str,
    *,
    first_name: str = "",
    seeker: bool = False,
    peer: bool = False,
    track: Track = Track.ENGINEERING,
) -> list[str]:
    """What is wrong with the pair, in words a writer can act on; empty when it passes.
    ``first_name`` (when known) is whom both texts must start with. ``peer``: a job seeker writes
    to an individual contributor, so the question asks who the right person is."""
    issues: list[str] = []
    note, message = note.strip(), message.strip()
    if not note:
        issues.append("the connection note is empty")
    elif len(note) > NOTE_MAX_CHARS:
        issues.append(
            f"the connection note is {len(note)} characters; LinkedIn allows"
            f" {NOTE_MAX_CHARS}: cut it"
        )
    low, high = MESSAGE_WORDS
    words = count_words(message)
    if words < low or words > high:
        issues.append(f"the message is {words} words; write {low} to {high}")
    elif len(message) > MESSAGE_MAX_CHARS:
        issues.append(
            f"the message is {len(message)} characters; keep it under {MESSAGE_MAX_CHARS}"
        )
    paragraphs = [p for p in message.splitlines() if p.strip()]
    if message and not MESSAGE_PARAGRAPHS[0] <= len(paragraphs) <= MESSAGE_PARAGRAPHS[1]:
        issues.append(
            f"the message is {len(paragraphs)} paragraph(s); write {MESSAGE_PARAGRAPHS[0]} short"
            " ones with a line break between"
        )
    questions = message.count("?")
    if questions != 1:
        issues.append(f"the message has {questions} questions; ask exactly one")
    asked = sentences_of(message)
    if seeker and peer and questions == 1 and asked and (why := peer_ask_problem(asked[-1], track)):
        issues.append(f"the message's question is wrong for this reader: {why}")
    if _STOCK_OPENER.match(note):
        issues.append("the connection note opens with 'saw' or 'noticed': open on the fact itself")
    if first_name.strip():
        if note and not _starts_with(note, first_name):
            issues.append(f"the connection note must start with their first name, {first_name}")
        if message and not _starts_with(message, first_name):
            issues.append(f"the message must start with their first name, {first_name}")
    for label, text in (("note", note), ("message", message)):
        issues.extend(_check_text(label, text, seeker=seeker))
    return issues


_SENTENCE_END = re.compile(r"(?<=[.?])\s+")


def shorten_note(note: str) -> str:
    """The note cut to whole sentences that fit LinkedIn's limit; unchanged when it already
    fits, or when not even the first sentence does."""
    note = note.strip()
    if len(note) <= NOTE_MAX_CHARS:
        return note
    kept = ""
    for sentence in _SENTENCE_END.split(note):
        trial = f"{kept} {sentence}".strip()
        if len(trial) > NOTE_MAX_CHARS:
            break
        kept = trial
    return kept if len(kept) >= MIN_SHORT_NOTE_CHARS else note
