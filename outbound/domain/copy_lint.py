"""Deterministic checks on a draft email: rules first, taste second.

Length, reading level, questions and style are measured on the paragraphs the writer produced
(``core``). Greeting, sign-off and footer are added by code, so the writer cannot shorten or
change them. A report with any issue is "flagged": the copy stage still hands the draft to the
operator, but with the reasons attached.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from outbound.domain.enums import Track, WorkspaceKind
from outbound.domain.footer import split_footer

# Phrases that mark a message as written by a model, a mass mailer or a nervous seller (the
# standard's §7.6 seed list, plus patterns this engine has produced). Matched case-insensitively
# with curly apostrophes made straight. A phrase starts on a word boundary; it also ends on one
# only when it is a whole word (``_WHOLE_WORD``), so "synerg" still catches synergies and
# "seamless" catches seamlessly, but "roi" does not catch "android".
BANNED_PHRASES = (
    # stock openers and fillers
    "i hope this email finds you well",
    "i hope this finds you well",
    "i hope you're doing well",
    "i hope you are doing well",
    "i hope you are having a great",
    "hope you're well",
    "hope you are well",
    "my name is",
    "i wanted to reach out",
    "i'm reaching out",
    "i am reaching out",
    "reaching out",
    "i came across",
    "i just wanted to",
    "just checking in",
    "just following up",
    "touch base",
    "touching base",
    "circle back",
    "i know you're busy",
    "sorry to bother you",
    "i'll keep this short",
    "allow me to introduce",
    "pick your brain",
    # the stock closing ask a model reaches for every time (live check, 2026-12-04)
    "something you want to improve",
    "something you'd like to improve",
    "something you're looking to improve",
    "improve this year",
    "on your radar this year",
    "caught my eye",
    "i noticed",
    "we believe",
    "delighted to connect",
    "partnership opportunit",
    "to whom it may concern",
    "dear sir or madam",
    "dear sir/madam",
    "dear hiring manager",
    "i am writing to express",
    # flattery
    "blown away",
    "love what you're doing",
    "huge fan",
    "amazing",
    "incredible",
    "inspiring",
    "visionary",
    "rockstar",
    "ninja",
    "guru",
    "impressive",
    "excellent track record",
    "we admire",
    "greatly admire",
    "strong potential",
    # buzzwords and vague claims
    "synerg",
    "leverage",
    "game-changer",
    "game changer",
    "game-changing",
    "cutting-edge",
    "best-in-class",
    "world-class",
    "revolutionary",
    "disruptive",
    "innovative solution",
    "seamless",
    "robust",
    "holistic",
    "next-generation",
    "paradigm",
    "unlock",
    "supercharge",
    "skyrocket",
    "10x",
    "turnkey",
    "end-to-end solution",
    "move the needle",
    "low-hanging fruit",
    "value-add",
    "empower",
    "streamline",
    "enhanced intelligence",
    "in today's fast-paced",
    "at the forefront",
    "in the realm of",
    "roi",
    "return on investment",
    # pressure and fake urgency
    "act now",
    "limited time",
    "only a few spots",
    "before it's too late",
    "urgent",
    "asap",
    "last chance",
    "don't miss out",
    "final notice",
    # guilt, presumption and a claim of earlier contact (this is a first email)
    "i never heard back",
    "you must have missed",
    "as per my last email",
    "i'm sure you'd agree",
    "no-brainer",
    "obviously",
    "as we discussed",
    "following up",
    "per our conversation",
    "our call",
    # a guess about the recipient's own business: only research may say what is true of them
    "i'd guess",
    "i would guess",
    "my guess",
    "usually means",
    "typically means",
    "i imagine",
    "probably",
    "must be",
    # patterns the writer repeats in every email, and stock transitions
    "that changes the shape of",
    "changes the shape of",
    "which is the interesting part",
    "the interesting part",
    "the harder part",
    "here's the thing",
    "worth noting",
    "that's mostly the part",
    # AI tells
    "delve",
    "tapestry",
    "navigate the complexities",
    "ever-evolving",
    "i trust this message",
    "rest assured",
    "furthermore",
    "moreover",
    # words that trip spam filters
    "free",
    "guarantee",
    "risk-free",
    "no obligation",
    "100%",
    "discount",
    "% off",
    "click here",
    "buy now",
    "winner",
    "congratulations",
)

# Banned phrases that must also end on a word boundary.
_WHOLE_WORD = frozenset(
    {
        "roi",
        "free",
        "urgent",
        "asap",
        "10x",
        "winner",
        "guru",
        "ninja",
        "probably",
        "must be",
        "our call",
        "obviously",
        "delve",
        "robust",
        "following up",
    }
)

# What a job seeker's note must not say, besides the phrases above (a note from a person to a
# person who hires; none of the seller's rules is weakened by these).
JOB_SEEKER_PHRASES = (
    "passionate",
    "perfect fit",
    "great fit",
    "dream company",
    "attached my resume",
    "attached my cv",
    "please find attached",
    "quick question",
    "hard-working",
    "hardworking",
    "team player",
    "fast learner",
    "detail-oriented",
    "results-driven",
    "self-starter",
    "go-getter",
    "any opportunity",
    "any role",
    "kindly",
    "do the needful",
    "revert back",
    "i would like to apply",
    "i really need",
    "give me a chance",
)

# Words in capitals that are acronyms, not shouting (standard §7.6).
CAPS_ALLOWLIST = frozenset(
    [
        "CEO",
        "CTO",
        "CFO",
        "COO",
        "VP",
        "SaaS",
        "API",
        "UK",
        "US",
        "USA",
        "EU",
        "B2B",
        "B2C",
        "AI",
        "ML",
        "HR",
        "IT",
        "ERP",
        "CRM",
        "SEO",
        "GDPR",
        "SQL",
        "AWS",
        "GCP",
        "iOS",
        "SDK",
        "KPI",
        "OKR",
        "QA",
        "UX",
        "UI",
        "PhD",
        "MBA",
    ]
)

# Subjects that read as bait or as a job-board form (standard §2.3, §3.1).
SUBJECT_BANNED = (
    "quick question",
    "did you see",
    "free",
    "guarantee",
    "urgent",
    "act now",
    "limited time",
    "last chance",
    "opportunity",
    "job application",
    "action required",
    "important",
)

# Things about a person's private life, never a reason to write to them (standard S19).
PERSONAL_WORDS = (
    "wife",
    "husband",
    "kids",
    "children",
    "vacation",
    "birthday",
    "illness",
    "maternity",
    "newborn",
    "divorce",
    "funeral",
)

URL_SHORTENERS = (
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "ow.ly",
    "buff.ly",
    "rebrand.ly",
    "cutt.ly",
    "is.gd",
    "lnkd.in",
)


@dataclass(frozen=True)
class LintRules:
    # The standard's target for a seller's first email is 50 to 90 words (§2.2). A workspace that
    # saved its own limits keeps them.
    first_touch_words: tuple[int, int] = (50, 90)
    follow_up_words: tuple[int, int] = (25, 50)
    subject_words: tuple[int, int] = (1, 4)
    subject_chars: int = 40
    # Flesch-Kincaid grade 8 is the standard's target; the syllable count is a heuristic, so a
    # little room is left for product names and unavoidable terms.
    max_reading_grade: float = 8.0
    questions: tuple[int, int] = (1, 1)  # one ask, as the last sentence
    max_dashes: int = 1  # em dashes; a person uses one now and then, a model uses many
    max_sentence_words: int = 25  # GOV.UK: split what is longer
    max_average_sentence: float = 16.0  # the prompt asks for 15; 16 allows for names and lists
    max_sentences: int = 8
    max_paragraphs: int = 4
    max_sentences_per_paragraph: int = 3
    max_long_words: int = 6  # words of four or more syllables, a proxy for jargon
    banned_phrases: tuple[str, ...] = BANNED_PHRASES
    # The one address a job seeker's note may carry (its proof-of-work page): exempt from the
    # no-link rule and not counted as words. Any other address is still flagged.
    allowed_url: str | None = None
    # A job seeker's first note must say that a role is wanted (see ``_WANTS_A_ROLE``).
    says_role_wanted: bool = False
    # What the message is called in the issues: a job seeker writes a note, not an email.
    noun: str = "email"
    # Capitalised words that are fine in this lead's text (names the profile or research uses).
    extra_caps: frozenset[str] = frozenset()
    # A seller's opener is about them, never "I ..." or "We ..."; a job seeker's may be "I saw".
    opener_not_about_sender: bool = True
    # Words and numbers the research and the sender's profile give; a number outside them is
    # invented. ``None`` skips the check (the revise path knows no research).
    known_text: str | None = None
    signature_lines: int = 4
    # The closing questions of this workspace's latest drafts: a new one must not repeat them.
    recent_asks: tuple[str, ...] = ()
    # The reader is a peer, not someone who hires (a job seeker's note asks who the right person
    # is, never "are you hiring?").
    peer_recipient: bool = False
    peer_track: Track = Track.ENGINEERING  # how that reader is spoken of

    @classmethod
    def with_length(
        cls, low: int, high: int, kind: WorkspaceKind = WorkspaceKind.SELLER
    ) -> LintRules:
        """The default rules with the workspace's first-email length; a job seeker's also
        refuse the extra phrases of ``JOB_SEEKER_PHRASES``."""
        if kind is WorkspaceKind.JOB_SEEKER:
            return cls(
                first_touch_words=(low, high),
                subject_words=(2, 6),
                subject_chars=60,
                max_reading_grade=9.0,  # stack names ("PostgreSQL", "Kubernetes") count heavy
                noun="note",
                says_role_wanted=True,
                opener_not_about_sender=False,
                banned_phrases=BANNED_PHRASES
                + tuple(p for p in JOB_SEEKER_PHRASES if p not in BANNED_PHRASES),
            )
        return cls(first_touch_words=(low, high))


# Style rules that steer the writer and the critic but never stop an approval: drafts written
# before the message standard (2026-12-04) must stay approvable, and a person may like a longer
# email. Everything else is about truth or safety (links, invented numbers, claims, the footer,
# banned phrases, the ask) and still needs a person's tick, as before.
ADVISORY_RULES = frozenset(
    {
        "length",
        "subject",
        "reading_level",
        "sentence_length",
        "structure",
        "jargon",
        "opener",
        "weak_opener",
        "caps",
        "typography",
        "ask_repeat",
        "ask_target",
        "stock_phrase",
        "role_match",
    }
)


@dataclass(frozen=True)
class LintIssue:
    rule: str
    message: str

    @property
    def blocks(self) -> bool:
        """Whether this issue makes a draft "flagged" (a tick before approval)."""
        return self.rule not in ADVISORY_RULES


@dataclass(frozen=True)
class LintReport:
    issues: tuple[LintIssue, ...] = field(default=())
    word_count: int = 0
    reading_grade: float = 0.0

    @property
    def flagged(self) -> bool:
        """Any issue that is about truth or safety; advisory style issues alone do not flag."""
        return any(i.blocks for i in self.issues)

    def to_json(self) -> dict[str, Any]:
        return {
            "flagged": self.flagged,
            "word_count": self.word_count,
            "reading_grade": round(self.reading_grade, 1),
            "issues": [{"rule": i.rule, "message": i.message} for i in self.issues],
        }

    def feedback(self) -> str:
        """The issues as instructions for a rewrite."""
        return "\n".join(f"- {issue.message}" for issue in self.issues)


_BULLET = re.compile(r"^\s*(?:[•\u2022\-*\u2013]|\d+[.)])\s+\S", re.MULTILINE)
_MARKDOWN = re.compile(r"\*\*|__|`|^\s*#{1,6}\s|(?<!\w)_[^_\s][^_]*_(?!\w)", re.MULTILINE)
_EMAIL_ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(?:com|io|co|net|org|ai|uk|de)/", re.IGNORECASE)
# Any plain way of saying a role is wanted or asking about one. Loose on purpose: it only catches
# a note that never mentions work at all; the critic judges the rest.
_WANTS_A_ROLE = re.compile(
    r"\b(?:looking (?:for|at|to)|open to|hiring|hire|roles?|positions?|openings?|join|"
    r"vacanc\w+|work(?:ing)? (?:on|as|with))\b",
    re.IGNORECASE,
)
_WORDS = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\u2019-]*")
_EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\u2300-\u23ff\ufe0f\u20e3]")
_INVISIBLE = re.compile("[\u00a0\u200b-\u200d\u2060\ufeff]")
_TOKEN = re.compile(r"\{|\}|\[|\]|<|>|\bTODO\b|\bXX+\b|lorem ipsum", re.IGNORECASE)
_CAPS_WORD = re.compile(r"\b[A-Z][A-Z0-9]{2,}\b")
_PREFIX = re.compile(r"^\s*(?:re|fwd?|fw)\s*:", re.IGNORECASE)
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_ASK_LENGTH = re.compile(r"\d{1,3}[- ](?:minutes?|mins?)\b", re.IGNORECASE)
_WEAK_ASK = re.compile(r"^(?:any )?thoughts\?$", re.IGNORECASE)
_SENTENCES = re.compile(r"(?<=[.!?])\s+")


def count_words(text: str) -> int:
    return len(_WORDS.findall(text))


_VOWEL_GROUP = re.compile(r"[aeiouy]+")
_SENTENCE_END = re.compile(r"[.!?]+(?:\s|$)")


def _syllables(word: str) -> int:
    """A count by vowel groups, with a silent final "e" dropped. Needs no word list."""
    word = re.sub(r"[^a-z]", "", word.lower())
    count = len(_VOWEL_GROUP.findall(word))
    if word.endswith("e") and not word.endswith(("le", "ee", "ye")) and count > 1:
        count -= 1
    return max(count, 1) if word else 0


def reading_grade(text: str) -> float:
    """Flesch-Kincaid grade level: 0.39 * words/sentence + 11.8 * syllables/word - 15.59."""
    words = _WORDS.findall(text)
    if not words:
        return 0.0
    sentences = max(len(_SENTENCE_END.findall(text.strip())), 1)
    syllables = sum(_syllables(w) for w in words)
    return 0.39 * len(words) / sentences + 11.8 * syllables / len(words) - 15.59


def sentences_of(text: str) -> list[str]:
    """The sentences of some paragraphs: split on . ? ! followed by a space or the end."""
    return [s for s in _SENTENCES.split(" ".join(text.split())) if s]


def unwrap(text: str) -> str:
    """Join lines a model hard-wrapped inside a paragraph (a phone breaks them badly), unless
    the text is a list, which is flagged instead."""
    if _BULLET.search(text):
        return text
    return re.sub(r"(?<!\n)\n(?!\n)", " ", text)


def core_of(email: str) -> str:
    """The paragraphs of an assembled email without its greeting, sign-off and footer."""
    main, _mark, _footer = split_footer(email)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", main.strip()) if p.strip()]
    if paragraphs and paragraphs[0].endswith(",") and "\n" not in paragraphs[0]:
        paragraphs = paragraphs[1:]  # "Hi Jane,"
    if len(paragraphs) > 1:
        last = paragraphs[-1].splitlines()
        if len(last) <= 5 and not re.search(r"[.?!]$", paragraphs[-1]):
            paragraphs = paragraphs[:-1]  # the sign-off and signature carry no full stop
    return "\n\n".join(paragraphs)


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    end = r"(?![\w])" if phrase in _WHOLE_WORD or phrase.endswith(("?", "%")) else ""
    return re.compile(r"(?<![\w])" + re.escape(phrase) + end)


def _straight(text: str) -> str:
    return text.replace("\u2019", "'").replace("\u2018", "'")


def _caps_issue(text: str, allowed: frozenset[str], where: str) -> LintIssue | None:
    shouted = [w for w in _CAPS_WORD.findall(text) if w not in CAPS_ALLOWLIST and w not in allowed]
    if shouted:
        return LintIssue(
            "caps", f"{where} has ALL CAPS words ({', '.join(shouted[:3])}); write them normally."
        )
    return None


def _is_title_case(subject: str) -> bool:
    """Three or more words, every long word capitalised: Title Case, not sentence case."""
    words = [w for w in subject.split() if len(w) > 3 and w[0].isalpha()]
    return len(subject.split()) >= 3 and len(words) >= 2 and all(w[0].isupper() for w in words)


def _numbers(text: str) -> set[str]:
    return {n.rstrip(".,").replace(",", "") for n in _NUMBER.findall(_ASK_LENGTH.sub(" ", text))}


def _subject_issues(subject: str, rules: LintRules) -> list[LintIssue]:
    low, high = rules.subject_words
    problems: list[str] = []
    words = count_words(subject)
    if not low <= words <= high:
        problems.append(f"{low} to {high} words (it has {words}; cut it to {high} at most)")
    if len(subject) > rules.subject_chars:
        problems.append(f"at most {rules.subject_chars} characters")
    if _PREFIX.search(subject):
        problems.append('no "Re:" or "Fwd:"')
    if re.search(r"[!?\[\](){}|]", subject) or _EMOJI.search(subject) or "%" in subject:
        problems.append("no ! ? % brackets or emoji")
    if subject[:1].isalpha() and not subject[:1].isupper():
        problems.append("a capital first letter")
    if _is_title_case(subject):
        problems.append("sentence case, not Title Case")
    shouted = [w for w in _CAPS_WORD.findall(subject) if w not in CAPS_ALLOWLIST]
    if shouted and not all(w in rules.extra_caps for w in shouted):
        problems.append("no ALL CAPS words")
    lowered = _straight(subject).lower()
    bait = [b for b in SUBJECT_BANNED if _phrase_pattern(b).search(lowered)]
    if bait:
        problems.append(f"not {bait[0]!r}")
    if not problems:
        return []
    return [
        LintIssue(
            "subject",
            f"Fix the subject {subject!r}: " + "; ".join(problems) + ". Sentence case, specific"
            " to them and true to the body, no clickbait.",
        )
    ]


# Titles of people who decide on hiring or can pass a note to one; anyone else with a title is a
# peer (an individual contributor). An empty title is unknown, so nobody is called a peer.
_DECIDER = re.compile(
    r"\b(?:manager|managers|head|director|directors|vp|vice president|founder|co-?founder|cto|ceo|"
    r"coo|cpo|chief|president|owner|partner|recruit\w*|talent|sourc(?:er|ing)|hr|human resources|"
    r"people (?:operations|partner|team|ops)|hiring|staffing|acquisition|principal|ta|hrbp|chro)\b",
    re.IGNORECASE,
)


# On the corporate track "HR" or "people" names the function, not who decides: an "HR Analyst"
# is a peer; a manager, lead, business partner or recruiter is not.
_CORPORATE_DECIDER = re.compile(
    r"\b(?:manager|managers|lead|leader|head|director|directors|vp|vice president|founder|"
    r"co-?founder|ceo|coo|chro|cpo|chief|president|owner|partner|hrbp|recruit\w*|"
    r"talent acquisition|hiring|sourc(?:er|ing))\b",
    re.IGNORECASE,
)


def is_peer_title(title: str, track: Track = Track.ENGINEERING) -> bool:
    """Whether a recipient with this title is an individual contributor: titled, and not a
    manager, head, director, VP, founder, CTO, recruiter or talent role."""
    decider = _CORPORATE_DECIDER if track is Track.CORPORATE else _DECIDER
    return bool(title.strip()) and not decider.search(title)


_ASKS_HIRING = re.compile(
    r"\b(?:are|do|can|will) you\b[^?.]*\b(?:hiring|hire|recruit\w*|have (?:any )?(?:open|roles?|"
    r"openings?|positions?|vacanc\w+))\b",
    re.IGNORECASE,
)
_ASKS_WHO = re.compile(
    r"\b(?:who|whom|whose|someone|anyone|somebody|the right person|your team|the team|"
    r"which team|point me|introduce|pass this)\b",
    re.IGNORECASE,
)


def peer_ask_problem(ask: str, track: Track = Track.ENGINEERING) -> str | None:
    """What is wrong with a closing question put to a peer: it asks them whether THEY are
    hiring, or it does not ask who the right person is (or whether their team is hiring)."""
    reader = "a colleague in this line of work" if track is Track.CORPORATE else "an engineer"
    if _ASKS_HIRING.search(ask):
        return (
            f"The reader is {reader}, not the person who hires: do not ask whether they are"
            " hiring. Ask who the right person is to talk to, or whether their team is hiring."
        )
    if not _ASKS_WHO.search(ask):
        return (
            f"The reader is {reader}, not the person who hires: ask who the right person is"
            " to talk to about this kind of work, or whether their team is hiring."
        )
    return None


_ASK_WORDS = re.compile(r"[a-z']{3,}")
_ASK_FILLER = frozenset(
    """the and you your are for that this with what how does have has any who not but can
    will""".split()  # noqa: SIM905
)


def repeats_ask(ask: str, recent: tuple[str, ...]) -> str | None:
    """The recent ask this one repeats (most of its content words are the same), if any."""
    words = {w for w in _ASK_WORDS.findall(ask.lower()) if w not in _ASK_FILLER}
    if len(words) < 3:
        return None
    for old in recent:
        before = {w for w in _ASK_WORDS.findall(old.lower()) if w not in _ASK_FILLER}
        if before and len(words & before) / len(words | before) >= 0.6:
            return old
    return None


def lint(
    *,
    body: str,
    subject: str,
    step: int,
    footer: str | None = None,
    core: str | None = None,
    rules: LintRules = LintRules(),  # noqa: B008 - frozen, so safe to share
) -> LintReport:
    """``body`` is the whole email as it will be saved, footer included.

    ``core`` is just the paragraphs the writer produced. When given, length and style are
    measured on it; otherwise on the paragraphs of ``body`` without greeting, sign-off and footer.
    """
    main = (
        core.strip() if core is not None else core_of(body.replace(footer, "") if footer else body)
    )
    if rules.allowed_url:
        main = main.replace(rules.allowed_url, " ")
    issues: list[LintIssue] = []

    low, high = rules.first_touch_words if step == 0 else rules.follow_up_words
    words = count_words(main)
    if not low <= words <= high:
        issues.append(
            LintIssue(
                "length", f"The {rules.noun} is {words} words; it must be {low} to {high} words."
            )
        )

    issues += _subject_issues(subject, rules)

    grade = reading_grade(main) if main else 0.0
    if grade > rules.max_reading_grade:
        issues.append(
            LintIssue(
                "reading_level",
                f"Reading grade is {grade:.1f}; it must be {rules.max_reading_grade:g} or lower. "
                "Use shorter sentences and plainer words.",
            )
        )

    sentences = sentences_of(main)
    longest = max((count_words(s) for s in sentences), default=0)
    if longest > rules.max_sentence_words:
        issues.append(
            LintIssue(
                "sentence_length",
                f"A sentence has {longest} words; split every sentence over"
                f" {rules.max_sentence_words} words.",
            )
        )
    average = words / len(sentences) if sentences else 0.0
    if average > rules.max_average_sentence:
        issues.append(
            LintIssue(
                "sentence_length",
                f"Sentences average {average:.0f} words; keep the average at"
                f" {rules.max_average_sentence:g} or fewer.",
            )
        )
    if step == 0:
        paragraphs = [p for p in re.split(r"\n\s*\n", main) if p.strip()]
        if len(sentences) > rules.max_sentences or len(paragraphs) > rules.max_paragraphs:
            issues.append(
                LintIssue(
                    "structure",
                    f"The {rules.noun} has {len(paragraphs)} paragraphs and {len(sentences)}"
                    f" sentences; use at most {rules.max_paragraphs} paragraphs and"
                    f" {rules.max_sentences} sentences.",
                )
            )
        if any(len(sentences_of(p)) > rules.max_sentences_per_paragraph for p in paragraphs):
            issues.append(
                LintIssue(
                    "structure",
                    f"A paragraph has more than {rules.max_sentences_per_paragraph} sentences."
                    " Write three short paragraphs (opener, relevance and proof, the ask) with a"
                    " blank line between them.",
                )
            )
        long_words = sum(1 for w in _WORDS.findall(main) if _syllables(w) >= 4)
        if long_words > rules.max_long_words:
            issues.append(
                LintIssue(
                    "jargon",
                    f"{long_words} long words (four syllables or more): use plainer words.",
                )
            )

    questions = main.count("?")
    low_q, high_q = rules.questions
    if not low_q <= questions <= high_q:
        issues.append(
            LintIssue(
                "call_to_action",
                f"The {rules.noun} has {questions} question marks; it needs exactly {high_q}."
                " End the last paragraph with one direct question that finishes with a"
                " question mark, and ask nothing else.",
            )
        )
    elif sentences and questions and not sentences[-1].endswith("?"):
        issues.append(
            LintIssue("call_to_action", "End with the question: it must be the last sentence.")
        )
    elif sentences and _WEAK_ASK.match(sentences[-1]):
        issues.append(
            LintIssue("call_to_action", 'Ask a real question about their work, not "Thoughts?".')
        )

    if step == 0 and sentences and sentences[-1].endswith("?"):
        if (repeated := repeats_ask(sentences[-1], rules.recent_asks)) is not None:
            issues.append(
                LintIssue(
                    "ask_repeat",
                    f"The closing question repeats one used recently ({repeated!r}). Ask it"
                    " another way, about the fact you opened with.",
                )
            )
        if (
            rules.peer_recipient
            and (problem := peer_ask_problem(sentences[-1], rules.peer_track)) is not None
        ):
            issues.append(LintIssue("ask_target", problem))

    if step == 0 and rules.says_role_wanted and not _WANTS_A_ROLE.search(main):
        issues.append(
            LintIssue(
                "role_wanted",
                f"The {rules.noun} must say plainly that the sender is looking for a role, and"
                " which kind, before the question.",
            )
        )

    about_sender = r"(?:I|My|We|Our)\b"
    if (
        step == 0
        and sentences
        and rules.opener_not_about_sender
        and re.match(about_sender, sentences[0])
    ):
        issues.append(
            LintIssue(
                "opener",
                "Do not open about the sender (I, my, we, our). Open with a fact about THEIR"
                " company.",
            )
        )
    if sentences and not rules.opener_not_about_sender and re.match(r"My\b", sentences[0]):
        issues.append(LintIssue("opener", "Do not open with 'My ...'; open with them."))
    if sentences and "hope" in sentences[0].lower() and "well" in sentences[0].lower():
        issues.append(LintIssue("opener", "Do not open with a wish for their wellbeing."))

    if _BULLET.search(main):
        issues.append(
            LintIssue("bullets", "Write paragraphs, not a list: remove every bullet or number.")
        )
    if _MARKDOWN.search(main):
        issues.append(
            LintIssue("markdown", "Plain text only: no bold, italics, headings or backticks.")
        )

    if main.count("\u2014") > rules.max_dashes:
        issues.append(
            LintIssue(
                "dashes",
                f"Use at most {rules.max_dashes} em dash; use full stops and commas instead.",
            )
        )

    if "!" in main or "!" in subject:
        issues.append(LintIssue("typography", "Remove every exclamation mark."))
    if _EMOJI.search(main) or _EMOJI.search(subject):
        issues.append(LintIssue("typography", "Remove the emoji."))
    if "..." in main or "\u2026" in main:
        issues.append(LintIssue("typography", "Remove the ellipsis (...)."))
    if _INVISIBLE.search(main) or _INVISIBLE.search(subject):
        issues.append(LintIssue("typography", "Remove non-breaking and zero-width characters."))
    if (shouted := _caps_issue(main, rules.extra_caps, f"The {rules.noun}")) is not None:
        issues.append(shouted)

    if step == 0 and _URL.search(main):
        issues.append(LintIssue("links", f"The first {rules.noun} must not contain a link."))
    if any(domain in main.lower() for domain in URL_SHORTENERS) or "utm_" in main.lower():
        issues.append(LintIssue("links", "Remove the shortened or tracking link."))

    if _EMAIL_ADDRESS.search(main):
        issues.append(
            LintIssue("address_in_body", "Remove the email address; the body must not contain one.")
        )

    if _TOKEN.search(main) or _TOKEN.search(subject):
        issues.append(
            LintIssue(
                "placeholder",
                "Remove the leftover placeholder: no braces, square or angle brackets, TODO, XX.",
            )
        )

    lowered = _straight(main).lower()
    for phrase in rules.banned_phrases:
        if _phrase_pattern(_straight(phrase).lower()).search(lowered):
            issues.append(LintIssue("banned_phrase", f"Remove the phrase {phrase!r}."))
    personal = [w for w in PERSONAL_WORDS if re.search(rf"\b{w}\b", lowered)]
    if personal:
        issues.append(
            LintIssue(
                "personal",
                f"Do not mention the reader's private life ({personal[0]!r}); only their company"
                " and role.",
            )
        )

    if rules.known_text is not None:
        known = _numbers(rules.known_text)
        invented = sorted(_numbers(main) - known)
        if invented:
            issues.append(
                LintIssue(
                    "number",
                    f"The number {invented[0]} is in neither the research nor the sender facts;"
                    " remove it or use exactly the number given.",
                )
            )

    if footer and footer not in body:
        issues.append(LintIssue("footer", "The required country footer is missing."))

    return LintReport(tuple(issues), words, grade)
