"""Copy as a small actor-critic loop in LangGraph.

    actor -> assemble -> critic -> (done | back to actor, at most twice; once more when the
                                    critic still finds a fact or the voice wrong)

The actor (a model) writes the paragraphs of the email and says which news item it opened with.
Code adds the greeting, signature and footer, so the legal text and the sign-off never depend on
a model's mood. The critic checks cheap, certain things first (the linter, that the source is
one of the company's own news items, and that the opening sentence is not another company's
news); only a draft that passes is shown to a model, for the two questions code cannot answer:
is every fact supported, and does it read like a person wrote it. A draft still failing after
two rewrites goes on, flagged, so the operator sees the problem instead of the engine hiding
it, and a draft the model could not judge is flagged too, never passed unchecked.
"""

from __future__ import annotations

import dataclasses
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, field_validator

from outbound.domain.copy_lint import (
    LintIssue,
    LintReport,
    LintRules,
    is_peer_title,
    lint,
    sentences_of,
    unwrap,
)
from outbound.domain.corporate_note_lint import (
    award_opener_issues,
    current_employer_issues,
    is_award_opener,
    posting_level_issues,
    role_match_issues,
    stock_phrase_issues,
    trimmed_subject,
    with_posting_title,
    without_award_opener,
    without_current_employer,
    without_posting_level,
    without_stock_phrases,
)
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import Track, WorkspaceKind
from outbound.domain.footer import FOOTER_MARK, signature_block, split_footer
from outbound.domain.job_roles import role_issues, roles_for_note
from outbound.domain.opener import borrowed_names, opening_sentence, retells, tells_own_news
from outbound.domain.private_terms import PrivateTerm, scrubbed, scrubbed_sources
from outbound.domain.profile_lists import (
    employer_issues,
    employer_names,
    for_prompt,
    level_words_in,
    terms_of,
    without_employer_sentences,
    without_levels,
    without_sensitive,
)
from outbound.domain.proof_page import (
    ProofPageContent,
    ProofPageError,
    build_facts,
    can_write_page,
    cleaned_of_claims,
    drop_link_line,
    headline_of,
    options_from,
    put_link_line,
    without_sources,
)
from outbound.domain.proof_rich import (
    Evidence,
    ItemExtra,
    Proposed,
    build_rich_content,
    evidence_from,
)
from outbound.domain.role_focus import without_conflicting_functions
from outbound.domain.sender_claims import claim_issues, remove_claims
from outbound.domain.track import public_profile, track_of
from outbound.prompts import copy as prompts
from outbound.prompts import proof as proof_prompts
from outbound.prompts.tracks import proof_for, seeker_for
from outbound.providers.errors import ProviderError
from outbound.providers.llm_json import ask_json as ask
from outbound.providers.ports import LlmClient

MAX_REWRITES = 2
# One more rewrite, with the critic's own words, when the last attempt still has a blocking
# ``human`` or ``grounded`` issue. If it is still there then, the draft stays flagged.
JUDGED_RULES = ("human", "grounded")
EXTRA_REWRITES = 1
# A rewrite that leaves as many failing checks as the one before is not going to get there, and
# style-only issues (advisory, they never flag) get one rewrite at most: the draft is settled.
STYLE_ATTEMPTS = 2
# A corporate seeker's note keeps being rewritten while its reading grade is over the limit or
# its opening is weak, up to this many writes; then it stays flagged (rule ``check_unmet``).
HARD_ATTEMPTS = 5
# Also tried again (never settled for) in a corporate note: more than three sentences in a
# paragraph, a subject over six words, a stock "what I do" triad, an ask that does not use the
# matched posting's title, "my current employer".
CORPORATE_HARD_RULES = (
    "weak_opener",
    "structure",
    "subject",
    "stock_phrase",
    "role_match",
    "current_employer",
)
CORPORATE_UNMET_RULES = ("reading_level", "weak_opener", "structure", "subject", "too_short")
GREETINGS = ("Hi", "Hello", "Dear")


@dataclass(frozen=True)
class ProofSeed:
    """What a job seeker's note needs to link a proof page: the secret token made in the stage
    (an existing draft keeps its own), the address it makes, and the person's saved sources."""

    token: str
    url: str
    sources: tuple[CandidateSource, ...] = ()
    reuse: bool = False  # a published page already stands: the note links it, none is written


@dataclass(frozen=True)
class CopyInput:
    sender: dict[str, Any]
    first_name: str
    title: str
    company_name: str
    research: dict[str, Any] = field(default_factory=dict)
    answers: dict[str, str] = field(default_factory=dict)
    notes: str = ""
    examples: tuple[tuple[str, str], ...] = ()
    footer: str | None = None
    rules: LintRules = field(default_factory=LintRules)
    kind: WorkspaceKind = WorkspaceKind.SELLER  # a job seeker's note, not a sales email
    proof: ProofSeed | None = None  # a job seeker's note may link a proof page
    recent_asks: tuple[str, ...] = ()  # how this workspace's latest drafts ended
    # A corporate note started from a bulk or stored-note path is written at most this many times
    # and stays flagged (``check_unmet``) rather than burning more calls; None: the usual limit.
    max_writes: int | None = None


@dataclass(frozen=True)
class CopyOutput:
    subject: str
    body: str
    snippets: dict[str, Any]
    report: LintReport
    attempts: int
    proof: dict[str, Any] | None = None  # the page's content (``ProofPageContent`` as JSON)
    proof_token: str | None = None  # its token, set exactly when ``proof`` is
    proof_reason: str | None = None  # why a note linked to nothing (``proof_page_reason``)


class Draft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    subject: str
    body: str
    based_on: str = ""
    fact_id: str = ""  # the research fact the opener states: N1 (news), S2 (site), P1, H1 (hook)

    @field_validator("fact_id", mode="before")
    @classmethod
    def _id(cls, value: Any) -> str:
        return str(value or "").strip().strip("[]").upper()

    @field_validator("subject")
    @classmethod
    def _one_line(cls, value: str) -> str:
        """A subject is a single line: newlines would make delivery fail, or inject headers."""
        return " ".join(value.split())

    @field_validator("body")
    @classmethod
    def _paragraphs(cls, value: str) -> str:
        """Single blank lines between paragraphs, and nothing before or after them."""
        return unwrap(re.sub(r"\n{3,}", "\n\n", value.replace("\r\n", "\n")).strip())


class _ClaimLine(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim: str = ""
    profile_line: str = ""


class _Verdict(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # A reply that does not say is not a pass: the model must answer both questions.
    grounded: bool = False
    human: bool = False
    # A job seeker's critic also says whether the note states that a role is wanted; the seller's
    # critic is never asked, so a missing answer is a pass.
    wants_role: bool = True
    problem: str = ""
    claims: list[_ClaimLine] = []  # a job seeker's critic lists each claim with its support


_NO_LINE = {"", "none", "n/a", "na", "no", "-", "null", "not given", "nothing"}


def unsupported_lines(verdict: _Verdict) -> list[str]:
    """The claims the critic found no profile line for."""
    return [c.claim for c in verdict.claims if c.profile_line.strip(" .\"'").lower() in _NO_LINE]


def greeting_for(sender: dict[str, Any]) -> str:
    chosen = str(sender.get("greeting") or "").strip()
    return chosen if chosen in GREETINGS else GREETINGS[0]


def assemble_email(inp: CopyInput, draft: Draft) -> str:
    """Greeting, the writer's paragraphs, sign-off and signature, then the footer after the
    delimiter ("-- " on its own line), which keeps the legal text apart from the signature."""
    body = f"{greeting_for(inp.sender)} {inp.first_name},\n\n{draft.body}"
    if inp.proof:  # its own line before the sign-off; removed again if no page gets written
        body = put_link_line(f"{body}\n\n{signature_block(inp.sender, inp.kind)}", inp.proof.url)
    else:
        body = f"{body}\n\n{signature_block(inp.sender, inp.kind)}"
    return f"{body}{FOOTER_MARK}{inp.footer}" if inp.footer else body


def news_sources(research: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The company's own dated news by url: what an email may say it opened with. Industry
    background (``triggers``) is about the sector, not about them, so it is never an opener."""
    found: dict[str, dict[str, Any]] = {}
    for item in research.get("news_items") or []:
        if isinstance(item, dict) and item.get("url"):
            found[str(item["url"])] = item
    return found


def _background_urls(research: dict[str, Any]) -> set[str]:
    return {
        str(item["url"])
        for item in research.get("triggers") or []
        if isinstance(item, dict) and item.get("url")
    }


def source_issues(
    draft: Draft, research: dict[str, Any], kind: WorkspaceKind = WorkspaceKind.SELLER
) -> list[LintIssue]:
    """The writer's claim about what it opened with, checked against what research found. A job
    seeker's note opens with what the company builds, so it need not open with news."""
    sources = news_sources(research)
    based_on = draft.based_on.strip()
    if based_on and based_on in _background_urls(research) and based_on not in sources:
        return [
            LintIssue(
                "source",
                "based_on is industry background, which is about their market, not about them."
                " Open with news about their company, or with a fact from their own site and"
                " leave based_on empty.",
            )
        ]
    if based_on and based_on not in sources:
        return [
            LintIssue(
                "source",
                "based_on is not one of the urls in the research notes. Copy a url exactly, or"
                " leave it empty if you opened with a fact from their site.",
            )
        ]
    if sources and not based_on and kind is not WorkspaceKind.JOB_SEEKER:
        first = next(iter(sources.values()))
        return [
            LintIssue(
                "opening",
                "The research found recent news about the company, but the email does not open"
                f" with it. Open with: {first.get('headline', '')} (url: {first.get('url', '')}).",
            )
        ]
    return []


def _texts(items: Any, *keys: str) -> list[str]:
    return [
        " ".join(str(item.get(k) or "") for k in keys)
        for item in items or []
        if isinstance(item, dict)
    ]


def check_opening(
    opening: str,
    *,
    company_name: str,
    research: dict[str, Any],
    examples: tuple[tuple[str, str], ...] = (),
) -> list[LintIssue]:
    """The opening sentence must be about this company. It borrows when it names a company that
    only the industry background or another lead's email mentions, not this lead's own
    research (rule ``borrowed_opener``), unless the sentence plainly tells the lead's own news."""
    own = [
        company_name,
        str(research.get("summary") or ""),
        *map(str, research.get("products") or []),
        *map(str, research.get("news") or []),
        *map(str, research.get("hooks") or []),
        *_texts(research.get("news_items"), "headline", "detail"),
    ]
    elsewhere = [
        *_texts(research.get("triggers"), "headline", "detail", "matters"),
        *(opening_sentence(text) for pair in examples for text in pair),
    ]
    named = borrowed_names(opening, own=own, elsewhere=elsewhere)
    if named and tells_own_news(opening, own=own, elsewhere=elsewhere):
        return []
    if not named:
        items = [
            " ".join(str(t.get(k) or "") for k in ("headline", "detail"))
            for t in research.get("triggers") or []
            if isinstance(t, dict)
        ]
        if not retells(opening, company=company_name, own=own, items=items):
            return []
        return [
            LintIssue(
                "borrowed_opener",
                "The opening is general industry news, not about their company. Open with news"
                " about their company or a fact from their own site.",
            )
        ]
    return [
        LintIssue(
            "borrowed_opener",
            "The opening is about "
            + ", ".join(n.capitalize() for n in named)
            + ", not about their company: it comes from industry background or another email."
            " Open with news about their company or a fact from their own site.",
        )
    ]


def opener_issues(draft: Draft, inp: CopyInput) -> list[LintIssue]:
    return check_opening(
        opening_sentence(draft.body),
        company_name=inp.company_name,
        research=inp.research,
        examples=inp.examples,
    )


_SITE_SAYS = re.compile(
    r"\b(?:your|the)\s+(?:(?:own|public|company|careers?|about|home)\s*page|site|website|web\s*site|"
    r"homepage|blog|docs|documentation)\s+(?:mentions?|says?|said|states?|lists?|notes?|shows?|"
    r"describes?|talks\s+about|highlights?|explains?)\b(.*)",
    re.IGNORECASE | re.DOTALL,
)
_FILLER = frozenset(
    """that this with your their which have from also about been were they what when into more most
    such only than then them these those will would could should there where while other some
    many much very just like over under after before""".split()  # noqa: SIM905
)


def _stem(word: str) -> str:
    return word[:5]


def _too_hard(report: LintReport) -> bool:
    return any(i.rule == "reading_level" for i in report.issues)


_SELLS = re.compile(r"\b(?:sells?|selling|offers?|provides?|supplies|supplying)\b", re.IGNORECASE)
_SIZE_OPENER = re.compile(
    r"\b\d[\d,.]*\+?\s+(?:employees|people|staff|team members|colleagues)\b"
    r"|\b(?:large|mid-?sized|small|growing|global|leading)\s+(?:company|business|organi[sz]ation|group)\b",
    re.IGNORECASE,
)
_LISTS = re.compile(
    r"\b(?:sells?|offers?|provides?|supplies|makes|runs)\b[^.]*?(?:,|\band\b)", re.I
)


def _ungrounded_sentence(draft: Draft, inp: CopyInput) -> str | None:
    """The first sentence that says what the company sells or offers without the research
    saying it, or None."""
    evidence = " ".join(
        [
            str(inp.research.get("summary") or ""),
            *map(str, inp.research.get("products") or []),
            *map(str, inp.research.get("news") or []),
            *_texts(inp.research.get("news_items"), "headline", "detail"),
        ]
    ).lower()
    known = {_stem(w) for w in re.findall(r"[a-z]{4,}", evidence)}
    name_words = set(re.findall(r"[a-z]{4,}", inp.company_name.lower()))
    for sentence in sentences_of(draft.body):
        if re.match(r"(?:I|My|I\u2019m|I'm|I've)\b", sentence) or not _SELLS.search(sentence):
            continue
        words = [
            w
            for w in re.findall(r"[a-z]{4,}", sentence.lower())
            if w not in _FILLER and w not in name_words and not _SELLS.fullmatch(w)
        ]
        if words and sum(1 for w in words if _stem(w) in known) / len(words) < 0.6:
            return sentence
    return None


def company_claim_issues(draft: Draft, inp: CopyInput) -> list[LintIssue]:
    """For a corporate seeker's note, two checks in code:

    - a sentence saying what the company sells, offers or provides must be in what research read
      (its summary, products and site lines); a hook idea is not evidence (rule ``grounded``);
    - an opening that only restates the company's size or lists what it sells is a weak opening
      (rule ``weak_opener``, advisory: it steers the rewrite)."""
    out: list[LintIssue] = []
    sentences = sentences_of(draft.body)
    if _ungrounded_sentence(draft, inp) is not None:
        out.append(
            LintIssue(
                "grounded",
                "The note says what the company sells or offers, but nothing the research"
                " read says that. State only what a line under 'From their own site' or"
                " 'Products' says, or drop the claim.",
            )
        )
    if sentences and (_SIZE_OPENER.search(sentences[0]) or _LISTS.search(sentences[0])):
        out.append(
            LintIssue(
                "weak_opener",
                "The opening only gives the company's size or lists what it sells. Open with one"
                " specific thing the sender's work connects to (a centre, a scale, a change).",
            )
        )
    return out


def without_company_claims(draft: Draft, inp: CopyInput) -> str | None:
    """The body without the unsupported "sells" sentence and a weak size-or-list opening, when
    at least two sentences are left and none cut was a question; else None."""
    sentences = sentences_of(draft.body)
    cut = []
    if (bad := _ungrounded_sentence(draft, inp)) is not None:
        cut.append(bad)
    if sentences and (
        _SIZE_OPENER.search(sentences[0])
        or _LISTS.search(sentences[0])
        or is_award_opener(sentences[0])
    ):
        cut.append(sentences[0])
    if not cut or any(c.rstrip().endswith("?") for c in cut):
        return None
    body = draft.body
    for sentence in cut:
        body = body.replace(sentence, "", 1)
    body = re.sub(r"[ \t]{2,}", " ", body)
    body = "\n".join(line.strip() for line in body.split("\n"))
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return body if len(sentences_of(body)) >= 2 else None


def opener_grounding_issues(draft: Draft, inp: CopyInput) -> list[LintIssue]:
    """What the opener rests on, checked in code (rule ``grounded``, which blocks approval):

    - the writer names the research fact it opens with (``fact_id``); a hook idea is an angle
      with no source, so an opener built on one is refused;
    - "your site says/mentions ..." must be in what research read on their own site (its summary,
      products and site lines), never in a hook idea or the writer's guess."""
    out: list[LintIssue] = []
    if draft.fact_id.startswith(prompts.HOOK_LABEL) and draft.fact_id[1:].isdigit():
        out.append(
            LintIssue(
                "grounded",
                f"The opener rests on a hook idea ({draft.fact_id}), which has no source. Open with"
                " a dated news item (N) or a fact listed under 'From their own site' (S) or"
                " 'Products' (P), and give its id in fact_id.",
            )
        )
    site = " ".join(
        [
            str(inp.research.get("summary") or ""),
            *map(str, inp.research.get("products") or []),
            *map(str, inp.research.get("news") or []),
        ]
    ).lower()
    known = {_stem(w) for w in re.findall(r"[a-z]{4,}", site)}
    for sentence in sentences_of(draft.body):
        said = _SITE_SAYS.search(sentence)
        if not said:
            continue
        words = [w for w in re.findall(r"[a-z]{4,}", said.group(1).lower()) if w not in _FILLER]
        if not words:
            continue
        found = sum(1 for w in words if _stem(w) in known)
        if found / len(words) < 0.6:
            out.append(
                LintIssue(
                    "grounded",
                    f"The email says what their site states ({said.group(0).strip()[:80]!r}), but"
                    " nothing the research read on their site says that. Say only what a line"
                    " under 'From their own site' or 'Products' says, or drop the claim.",
                )
            )
            break
    return out


def opening_of_email(email: str) -> str:
    """The opening sentence of a whole email as stored (greeting first, footer last)."""
    paragraphs = [p.strip() for p in split_footer(email)[0].split("\n\n") if p.strip()]
    if paragraphs and paragraphs[0].rstrip().endswith(","):  # "Hi Jane,"
        paragraphs = paragraphs[1:]
    return opening_sentence("\n\n".join(paragraphs))


class CopyState(TypedDict, total=False):
    attempt: int
    draft: Draft
    body: str
    report: LintReport
    feedback: str
    passed: bool
    problem: str
    problem_rule: str
    failing: int  # how many checks the last draft failed, to stop when a rewrite does not help
    settled: bool  # no further rewrite: it would not help
    hard: bool  # a corporate note's grade or opening still fails: try again until HARD_ATTEMPTS
    proof_tries: int
    proof_content: ProofPageContent | None
    proof_problem: str
    proof_passed: bool
    proof_none: bool
    proof_last: tuple[str, list[tuple[str, str, Any]]]
    proof_why: str  # why there is no page: nothing_to_show, not_supported or failed_check


class _ProofItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = ""
    text: str = ""
    source: int | str | None = None
    match: str | None = None
    metric: dict[str, Any] | None = None
    how: dict[str, Any] | None = None


class _ProofDraft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    noticed: str = ""
    noticed_sources: list[int | str] = []
    figures: list[dict[str, Any]] = []
    done: list[_ProofItem] = []
    record: dict[str, Any] | None = None


class _ProofVerdict(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # A reply that does not say is not a pass: every question must be answered true.
    grounded: bool = False
    respectful: bool = False
    no_invented_numbers: bool = False
    bad_sources: list[int] = []  # items (from 1) whose source does not show them
    problem: str = ""


def _verdict(llm: LlmClient, draft: Draft, inp: CopyInput) -> _Verdict:
    """The critic model's answer, in the words of the workspace's kind."""
    seeker = inp.kind is WorkspaceKind.JOB_SEEKER
    seeker_prompts = seeker_for(track_of(inp.sender))
    verdict = ask(
        llm,
        seeker_prompts.SEEKER_CRITIC_SYSTEM_PROMPT if seeker else prompts.CRITIC_SYSTEM_PROMPT,
        (
            seeker_prompts.build_seeker_critic_user_prompt
            if seeker
            else prompts.build_critic_user_prompt
        )(inp.company_name, inp.sender, inp.research, draft.body, draft.based_on, inp.notes),
        _Verdict,
    )
    return _seeker_verdict(verdict, seeker)


def _seeker_verdict(verdict: _Verdict, seeker: bool) -> _Verdict:
    if seeker and (loose := unsupported_lines(verdict)):  # a claim with no profile line behind it
        said = "; ".join(f"“{c}”" for c in loose[:4])
        verdict = verdict.model_copy(
            update={
                "grounded": False,
                "problem": f"{verdict.problem} No profile line supports: {said}.".strip(),
            }
        )
    if (
        seeker and not verdict.wants_role
    ):  # no plain sentence that a role is wanted, or a wrong kind
        verdict = verdict.model_copy(
            update={
                "human": False,
                "problem": verdict.problem
                or "Say plainly that the sender is looking for a role, and which kind the "
                "profile gives; name no other kind of work.",
            }
        )
    return verdict


class _BatchVerdicts(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verdicts: list[_Verdict]


BATCH_LIMIT = 5
_BATCH_ASK = (
    "\n\nSeveral notes follow, each under its own === NOTE n === line. Judge every one on its "
    "own by the rules above and answer once, as JSON of the form "
    '{"verdicts": [<one answer object per note, in order>]}.'
)


def verdicts_for(llm: LlmClient, drafts: Sequence[Draft], inp: CopyInput) -> list[_Verdict]:
    """One critic call that judges up to ``BATCH_LIMIT`` notes, one verdict per note in order.
    For a caller that already holds several candidates (none does yet); a lone note, or a reply
    with the wrong number of verdicts, falls back to one call per note."""
    if len(drafts) > BATCH_LIMIT:
        out: list[_Verdict] = []
        for i in range(0, len(drafts), BATCH_LIMIT):
            out += verdicts_for(llm, drafts[i : i + BATCH_LIMIT], inp)
        return out
    if len(drafts) < 2:
        return [_verdict(llm, d, inp) for d in drafts]
    seeker = inp.kind is WorkspaceKind.JOB_SEEKER
    seeker_prompts = seeker_for(track_of(inp.sender))
    build = (
        seeker_prompts.build_seeker_critic_user_prompt
        if seeker
        else prompts.build_critic_user_prompt
    )
    user = "\n\n".join(
        f"=== NOTE {n} ===\n"
        + build(inp.company_name, inp.sender, inp.research, d.body, d.based_on, inp.notes)
        for n, d in enumerate(drafts, 1)
    )
    system = (
        seeker_prompts.SEEKER_CRITIC_SYSTEM_PROMPT if seeker else prompts.CRITIC_SYSTEM_PROMPT
    ) + _BATCH_ASK
    try:
        batch: _BatchVerdicts | None = ask(llm, system, user, _BatchVerdicts)
    except ProviderError:
        batch = None
    if batch is None or len(batch.verdicts) != len(drafts):
        return [_verdict(llm, d, inp) for d in drafts]
    return [_seeker_verdict(v, seeker) for v in batch.verdicts]


def _judge(llm: LlmClient, draft: Draft, inp: CopyInput) -> LintIssue | None:
    """The model's two questions for a draft that failed the cheap checks on its last try;
    None when it passes them (the cheap issues already flag it)."""
    verdict = _verdict(llm, draft, inp)
    if verdict.grounded and verdict.human:
        return None
    problem = verdict.problem or (
        "A fact is not in the research notes." if not verdict.grounded else "It reads as AI."
    )
    return LintIssue("grounded" if not verdict.grounded else "human", problem)


def _known_text(inp: CopyInput) -> str:
    """Everything the writer may take a number or a name from: the sender's profile, the research,
    the answers and the notes about the lead."""
    return json.dumps(
        [
            public_profile(without_sensitive(inp.sender)),
            inp.research,
            inp.answers,
            inp.notes,
            inp.company_name,
            inp.title,
        ],
        default=str,
        ensure_ascii=False,
    )


def _source_texts(inp: CopyInput) -> list[str]:
    """The person's own sources (résumé, site, LinkedIn): where their employers are named."""
    return [s.text for s in inp.proof.sources if s.text] if inp.proof else []


def _without_private(inp: CopyInput, terms: Sequence[PrivateTerm]) -> CopyInput:
    """The input as the model may see it: the person's private terms replaced everywhere their
    own words come from, and the lists of terms and employers gone."""
    proof = inp.proof
    if proof:
        proof = dataclasses.replace(proof, sources=scrubbed_sources(proof.sources, terms))
    sender = for_prompt(inp.sender, _source_texts(inp))
    if track_of(sender) is Track.CORPORATE:  # a level the person wrote is not the writer's to say
        roles = sender.get("roles_sought") or []
        sender = {
            k: without_conflicting_functions(without_levels(v), roles)
            if k in ("narrative", "mission") and isinstance(v, str)
            else v
            for k, v in sender.items()
        }
    return dataclasses.replace(
        inp,
        sender=sender,
        notes=scrubbed(inp.notes, terms),
        examples=scrubbed(inp.examples, terms),
        proof=proof,
    )


def _with_body(draft: Draft, body: str | None) -> Draft | None:
    return draft.model_copy(update={"body": body}) if body else None


def _given(inp: CopyInput) -> str:
    """What the sender's own profile says about their level: roles sought and current title."""
    roles = " ".join(str(r) for r in inp.sender.get("roles_sought") or [])
    return f"{roles} {inp.sender.get('signature_title') or ''}"


def _with_posting_level(draft: Draft, roles: Any, given: str) -> Draft | None:
    body = without_posting_level(draft.body, roles, given)
    subject = without_posting_level(draft.subject, roles, given)
    if body is None and subject is None:
        return None
    return draft.model_copy(
        update={"body": body or draft.body, "subject": subject or draft.subject}
    )


def _with_subject(draft: Draft, subject: str | None) -> Draft | None:
    return draft.model_copy(update={"subject": subject}) if subject else None


def build_copy_graph(  # type: ignore[no-untyped-def]
    llm: LlmClient, inp: CopyInput, critic_llm: LlmClient | None = None
):
    judge_llm = critic_llm or llm  # a corporate note's checks may use a cheaper model
    private = terms_of(inp.sender)
    employers = employer_names(inp.sender, _source_texts(inp))  # kept out of the note itself
    inp = _without_private(inp, private)
    low, high = inp.rules.first_touch_words
    known = _known_text(inp)
    rules = dataclasses.replace(
        inp.rules,
        known_text=known,
        recent_asks=inp.recent_asks,
        peer_recipient=inp.kind is WorkspaceKind.JOB_SEEKER
        and is_peer_title(inp.title, track_of(inp.sender)),
        peer_track=track_of(inp.sender),
        extra_caps=inp.rules.extra_caps | frozenset(re.findall(r"\b[A-Z][A-Z0-9]{2,}\b", known)),
    )

    def actor(state: CopyState) -> CopyState:
        previous = state.get("draft")
        seeker = inp.kind is WorkspaceKind.JOB_SEEKER
        seeker_prompts = seeker_for(track_of(inp.sender))
        build_user = (
            seeker_prompts.build_seeker_actor_user_prompt
            if seeker
            else prompts.build_actor_user_prompt
        )
        user = build_user(
            sender=inp.sender,
            recipient=inp.first_name,
            title=inp.title,
            company=inp.company_name,
            research=inp.research,
            answers=inp.answers,
            notes=inp.notes,
            examples=inp.examples,
            feedback=state.get("feedback", ""),
            previous=previous.body if previous else "",
            recent_asks=inp.recent_asks,
        )
        system = (
            seeker_prompts.seeker_actor_system_prompt(low, high)
            if seeker
            else prompts.actor_system_prompt(low, high)
        )
        written = ask(llm, system, user, Draft)
        written = written.model_copy(  # checked on the way out too
            update={
                "subject": scrubbed(written.subject, private),
                "body": scrubbed(written.body, private),
            }
        )
        return {"attempt": state.get("attempt", 0) + 1, "draft": written}

    def assemble(state: CopyState) -> CopyState:
        return {"body": assemble_email(inp, state["draft"])}

    def checked(draft: Draft, body: str) -> LintReport:
        """The cheap, certain checks of one draft. A job seeker's note is also checked for what
        it says about the sender (``domain.sender_claims``): nothing the profile does not give."""
        report = lint(
            body=body,
            subject=draft.subject,
            step=0,
            footer=inp.footer,
            core=draft.body,
            rules=rules,
        )
        extra = [
            *source_issues(draft, inp.research, inp.kind),
            *opener_issues(draft, inp),
            *opener_grounding_issues(draft, inp),
        ]
        if inp.kind is WorkspaceKind.JOB_SEEKER:
            extra += [
                LintIssue("sender_claim", why)
                for why in (
                    *claim_issues(draft.body, inp.sender),
                    *claim_issues(draft.subject, inp.sender, subject=True),
                )
            ]
            extra += [
                LintIssue("open_role", why)
                for why in role_issues(draft.body, roles_for_note(inp.research))
            ]
        if track_of(inp.sender) is Track.CORPORATE and (
            said := level_words_in(f"{draft.subject}\n{draft.body}")
        ):
            given = " ".join(str(r) for r in inp.sender.get("roles_sought") or []).lower()
            given += " " + str(inp.sender.get("signature_title") or "").lower()
            if said[0].lower() not in given:
                extra.append(
                    LintIssue(
                        "level_named",
                        f"The note says \u201c{said[0]}\u201d, a level the sender never gave."
                        " Name the kind of work only.",
                    )
                )
        if track_of(inp.sender) is Track.CORPORATE and inp.kind is WorkspaceKind.JOB_SEEKER:
            extra += company_claim_issues(draft, inp)
            extra += [
                *stock_phrase_issues(draft.body),
                *award_opener_issues(draft.body),
                *current_employer_issues(f"{draft.subject}\n{draft.body}"),
                *role_match_issues(draft.body, roles_for_note(inp.research)),
                *posting_level_issues(
                    f"{draft.subject}\n{draft.body}", roles_for_note(inp.research), _given(inp)
                ),
            ]
        if employers:
            extra += [
                LintIssue(
                    "employer_named",
                    "The note names an employer of the sender. Leave it out and say what the work"
                    " was in general words; never 'my current employer'.",
                )
                for _ in employer_issues(f"{draft.subject}\n{draft.body}", employers)[:1]
            ]
        if extra:
            report = LintReport((*report.issues, *extra), report.word_count, report.reading_grade)
        return report

    # Only a job seeker's note stops rewriting early; a seller's graph is exactly what it was.
    seeker_note = inp.kind is WorkspaceKind.JOB_SEEKER

    def whole(before: str, after: LintReport, after_body: str) -> bool:
        """A corporate note's cut is kept only when the note is still whole: at least the
        minimum length, and still asking its question if it asked one."""
        if not (seeker_note and track_of(inp.sender) is Track.CORPORATE):
            return True
        return after.word_count >= low and ("?" in after_body or "?" not in before)

    def code_fixed(draft: Draft, body: str, report: LintReport) -> tuple[Draft, str, LintReport]:
        """A corporate note's faults that code can mend (an award opener, the stock triad, "my
        current employer", a subject over six words), mended on every try, each kept only when
        it leaves fewer failing checks. A paragraph over three sentences is the model's."""
        rules_failed = {i.rule for i in report.issues}
        steps: list[tuple[bool, Callable[[Draft], Draft | None]]] = [
            (
                "weak_opener" in rules_failed,
                lambda d: _with_body(d, without_award_opener(d.body)),
            ),
            (
                "stock_phrase" in rules_failed,
                lambda d: _with_body(d, without_stock_phrases(d.body)),
            ),
            (
                "current_employer" in rules_failed,
                lambda d: (
                    _with_body(d, without_current_employer(d.body))
                    if not current_employer_issues(d.subject)
                    else None
                ),
            ),
            (
                "role_match" in rules_failed,
                lambda d: _with_body(d, with_posting_title(d.body, roles_for_note(inp.research))),
            ),
            (
                "posting_level" in rules_failed,
                lambda d: _with_posting_level(d, roles_for_note(inp.research), _given(inp)),
            ),
            (
                "subject" in rules_failed,
                lambda d: _with_subject(
                    d, trimmed_subject(d.subject, min(6, rules.subject_words[1]))
                ),
            ),
        ]
        for wanted, fix in steps:
            if not wanted:
                continue
            candidate = fix(draft)
            if candidate is None:
                continue
            new_body = assemble_email(inp, candidate)
            after = checked(candidate, new_body)
            before_rules = {i.rule for i in report.issues}
            if (
                len(after.issues) < len(report.issues)
                and {i.rule for i in after.issues} <= before_rules
                and after.word_count * 2 >= report.word_count
                and whole(body, after, new_body)
            ):
                draft, body, report = candidate, new_body, after  # fewer, and nothing new
        return draft, body, report

    def critic(state: CopyState) -> CopyState:
        draft, body = state["draft"], state["body"]
        report = checked(draft, body)
        corporate = seeker_note and track_of(inp.sender) is Track.CORPORATE
        if corporate and report.issues:  # what code can fix is fixed before any model is asked
            draft, body, report = code_fixed(draft, body, report)
        attempt, before = state.get("attempt", 0), state.get("failing")
        failing = len(report.issues)
        # A job seeker's note stops when a rewrite did not cut the failing checks, or when only
        # style is left after one rewrite: more tries would end the same.
        settled = (
            seeker_note
            and failing > 0
            and attempt >= STYLE_ATTEMPTS
            and (
                (before is not None and failing >= before)
                # style alone settles a draft, but never a reading grade over the limit
                or (not report.flagged and not _too_hard(report))
            )
        )
        hard = corporate and (
            _too_hard(report) or any(i.rule in CORPORATE_HARD_RULES for i in report.issues)
        )
        if hard and attempt < HARD_ATTEMPTS:
            settled = False  # a grade or opening that fails is tried again, not given up on
        last = (attempt >= HARD_ATTEMPTS if hard else attempt > MAX_REWRITES) or settled
        capped = corporate and inp.max_writes is not None and attempt >= inp.max_writes
        if capped:  # a bulk or stored-note rewrite stops here and stays flagged for a person
            settled = last = True
        if (
            last
            and inp.kind is WorkspaceKind.JOB_SEEKER
            and any(i.rule == "sender_claim" for i in report.issues)
            and (cleaned := remove_claims(draft.body, inp.sender)) is not None
        ):  # the last try: cut the sentence that says what the profile does not, if that is clean
            candidate = draft.model_copy(update={"body": cleaned})
            after = checked(candidate, assemble_email(inp, candidate))
            if len(after.issues) < len(report.issues) and whole(
                body, after, assemble_email(inp, candidate)
            ):
                draft, body, report = candidate, assemble_email(inp, candidate), after
        if (
            last
            and corporate
            and any(i.rule in ("grounded", "weak_opener") for i in report.issues)
            and (trimmed := without_company_claims(draft, inp)) is not None
        ):  # the last try: cut the unsupported "sells" sentence and a weak opening
            candidate = draft.model_copy(update={"body": trimmed})
            after = checked(candidate, assemble_email(inp, candidate))
            if len(after.issues) <= len(report.issues) and whole(
                body, after, assemble_email(inp, candidate)
            ):
                draft, body, report = candidate, assemble_email(inp, candidate), after
        if last and any(i.rule == "employer_named" for i in report.issues):
            # the last try: cut the sentences that name an employer; a note that still names one
            # stays flagged and is never ready
            cut = without_employer_sentences(draft.body, employers)
            if cut is not None and not employer_issues(draft.subject, employers):
                candidate = draft.model_copy(update={"body": cut})
                after = checked(candidate, assemble_email(inp, candidate))
                if len(after.issues) <= len(report.issues):  # privacy beats length
                    draft, body, report = candidate, assemble_email(inp, candidate), after
        if last and corporate and any(i.rule == "current_employer" for i in report.issues):
            # the last try: cut the sentence that says "my current employer"
            cut = without_current_employer(draft.body)
            if cut is not None and not current_employer_issues(draft.subject):
                candidate = draft.model_copy(update={"body": cut})
                after = checked(candidate, assemble_email(inp, candidate))
                if len(after.issues) <= len(report.issues):  # privacy beats length
                    draft, body, report = candidate, assemble_email(inp, candidate), after
        if last and corporate:
            # A grade, opening, structure or subject that still fails after every try is never
            # shown as ready.
            if report.word_count < low:  # a note this short is never sendable
                report = LintReport(
                    (
                        *report.issues,
                        LintIssue(
                            "too_short",
                            f"The note is {report.word_count} words; it needs at least {low}.",
                        ),
                    ),
                    report.word_count,
                    report.reading_grade,
                )
            unmet = [i for i in report.issues if i.rule in CORPORATE_UNMET_RULES]
            if unmet:
                report = LintReport(
                    (
                        *report.issues,
                        LintIssue(
                            "check_unmet",
                            "This note still fails a check ("
                            + unmet[0].message.split(".")[0]
                            + "). Rewrite it, or edit it, before approving.",
                        ),
                    ),
                    report.word_count,
                    report.reading_grade,
                )
        if report.issues:  # style issues steer the rewrite too, though they never block approval
            # The last attempt is judged by the model too, so a draft is never saved unchecked.
            if last and not corporate:  # a corporate note that fails code checks is not judged
                judged = _judge(judge_llm, draft, inp)
                if judged is not None:
                    report = LintReport(
                        (*report.issues, judged), report.word_count, report.reading_grade
                    )
            return {
                "draft": draft,
                "body": body,
                "report": report,
                "feedback": report.feedback(),
                "passed": False,
                "problem": "",
                "problem_rule": "",
                "failing": failing,
                "settled": settled,
                "hard": bool(hard and not last),
            }
        verdict = _verdict(judge_llm, draft, inp)
        if verdict.grounded and verdict.human:
            return {
                "draft": draft,
                "body": body,
                "report": report,
                "feedback": "",
                "passed": True,
                "problem": "",
                "problem_rule": "",
            }
        problem = verdict.problem or (
            "A fact is not in the research notes." if not verdict.grounded else "It reads as AI."
        )
        return {
            "draft": draft,
            "body": body,
            "report": report,
            "feedback": f"- {problem}",
            "passed": False,
            "problem": problem,
            "problem_rule": "grounded" if not verdict.grounded else "human",
            "failing": 1,
            # the critic's problem survived a rewrite that had only that problem to fix; a
            # corporate note is rewritten until HARD_ATTEMPTS rather than settled for
            "settled": (
                attempt >= HARD_ATTEMPTS or capped
                if corporate
                else seeker_note
                and attempt > 1
                and before == 1
                and state.get("problem_rule") == ("grounded" if not verdict.grounded else "human")
            ),
            "hard": bool(corporate and attempt < HARD_ATTEMPTS),
        }

    # A job seeker's note may link a page: why this engineer fits this company. It is written
    # after the note is settled (passed, or out of tries) and only when there is something to
    # say; a seller's graph is exactly what it was.
    proof_options = options_from(inp.proof.sources) if inp.proof else ()
    proof_facts = build_facts(inp.sender, inp.proof.sources if inp.proof else ())
    proof_evidence: Evidence = evidence_from(
        inp.sender, proof_options, inp.proof.sources if inp.proof else (), inp.research
    )
    person = str(inp.sender.get("signature_name") or "")
    page_prompts = proof_for(track_of(inp.sender))
    proof_possible = (
        inp.kind is WorkspaceKind.JOB_SEEKER
        and inp.proof is not None
        and not inp.proof.reuse
        and can_write_page(proof_options, inp.sender)
        and _has_research(inp.research)
    )

    def route(state: CopyState) -> Literal["actor", "proof_write", "__end__"]:
        attempt = state["attempt"]
        done: Literal["proof_write", "__end__"] = "proof_write" if proof_possible else "__end__"
        if state.get("hard") and not state["passed"] and not state.get("settled"):
            return "actor"  # attempts are bounded by HARD_ATTEMPTS in the critic
        if state["passed"] or state.get("settled") or attempt > MAX_REWRITES + EXTRA_REWRITES:
            return done
        if attempt > MAX_REWRITES:
            # The last ordinary attempt is over. One more try, with the critic's words, only when
            # it still reads wrong or ungrounded; if that fails too the draft stays flagged.
            report = state.get("report")
            judged = state.get("problem_rule") in JUDGED_RULES or (
                report is not None and any(i.rule in JUDGED_RULES for i in report.issues)
            )
            return "actor" if judged and attempt == MAX_REWRITES + 1 else done
        return "actor"

    def proof_write(state: CopyState) -> CopyState:
        tries = state.get("proof_tries", 0)
        last = state.get("proof_last")
        written = ask(
            llm,
            page_prompts.PROOF_WRITER_SYSTEM_PROMPT,
            page_prompts.build_proof_writer_user_prompt(
                profile=inp.sender,
                options=proof_options,
                company=inp.company_name,
                research=inp.research,
                feedback=state.get("proof_problem", ""),
                previous=proof_prompts._page_text(*last) if last else "",
                resumes=proof_evidence.resumes,
                facts=proof_facts,
            ),
            _ProofDraft,
        )
        if private:
            written = _ProofDraft.model_validate(scrubbed(written.model_dump(), private))
        noticed = written.noticed
        items = [(i.title, i.text, i.source) for i in written.done]
        if not noticed.strip() or not items:  # nothing the research supports: no page
            return {
                "proof_tries": tries + 1,
                "proof_none": True,
                "proof_content": None,
                "proof_why": "not_supported",
            }
        if tries >= 1:  # the last try: cut what the profile does not say about the person
            noticed, items = cleaned_of_claims(noticed, items, inp.sender)
        try:
            content = build_rich_content(
                person=person,
                headline=headline_of(inp.sender),
                company=inp.company_name,
                noticed=noticed,
                items=items,
                options=proof_options,
                facts=proof_facts,
                evidence=proof_evidence,
                proposed=Proposed(
                    items=[ItemExtra(i.match or "", i.metric, i.how) for i in written.done],
                    figures=written.figures,
                    noticed_sources=written.noticed_sources,
                    record=written.record,
                ),
            )
        except ProofPageError as error:  # the cheap checks first, as for the note
            return {
                "proof_tries": tries + 1,
                "proof_none": False,
                "proof_content": None,
                "proof_problem": f"- {error}",
                "proof_last": (noticed, items),
                "proof_passed": False,
                "proof_why": "failed_check",
            }
        return {
            "proof_tries": tries + 1,
            "proof_none": False,
            "proof_content": content,
            "proof_problem": "",
            "proof_last": (noticed, items),
        }

    def proof_check(state: CopyState) -> CopyState:
        content = state.get("proof_content")
        if state.get("proof_none") or content is None:
            return {"proof_passed": False}
        last = state["proof_last"]
        verdict = ask(
            llm,
            page_prompts.PROOF_CRITIC_SYSTEM_PROMPT,
            page_prompts.build_proof_critic_user_prompt(
                profile=inp.sender,
                options=proof_options,
                company=inp.company_name,
                research=inp.research,
                noticed=last[0],
                done=last[1],
                content=content,
                resumes=proof_evidence.resumes,
            ),
            _ProofVerdict,
        )
        if verdict.respectful and verdict.no_invented_numbers and verdict.bad_sources:
            # The words are true and only a source does not show its item: code takes that
            # source off, and the page stands. A source number is never a reason to lose a note.
            fixed = without_sources(content, [n - 1 for n in verdict.bad_sources])
            return {"proof_passed": True, "proof_problem": "", "proof_content": fixed}
        if verdict.grounded and verdict.respectful and verdict.no_invented_numbers:
            return {"proof_passed": True, "proof_problem": ""}
        problem = verdict.problem or "A claim on the page is not supported by the sources."
        return {"proof_passed": False, "proof_problem": f"- {problem}", "proof_why": "failed_check"}

    def proof_route(state: CopyState) -> Literal["proof_write", "__end__"]:
        if state.get("proof_none") or state.get("proof_passed"):
            return "__end__"
        return "proof_write" if state.get("proof_tries", 0) <= 1 else "__end__"  # one rewrite

    graph = StateGraph(CopyState)
    graph.add_node("actor", actor)
    graph.add_node("assemble", assemble)
    graph.add_node("critic", critic)
    graph.add_edge(START, "actor")
    graph.add_edge("actor", "assemble")
    graph.add_edge("assemble", "critic")
    if proof_possible:
        graph.add_node("proof_write", proof_write)
        graph.add_node("proof_check", proof_check)
        graph.add_edge("proof_write", "proof_check")
        graph.add_conditional_edges(
            "proof_check", proof_route, {"proof_write": "proof_write", "__end__": END}
        )
        graph.add_conditional_edges(
            "critic", route, {"actor": "actor", "proof_write": "proof_write", "__end__": END}
        )
    else:
        graph.add_conditional_edges("critic", route, {"actor": "actor", "__end__": END})
    return graph.compile()


def _has_research(research: dict[str, Any]) -> bool:
    """Whether research found anything about what the company builds (a summary, a product, a
    hook or its own news): without it no observation can be supported."""
    return any(research.get(k) for k in ("summary", "products", "hooks", "news", "news_items"))


def run_copy(llm: LlmClient, inp: CopyInput, critic_llm: LlmClient | None = None) -> CopyOutput:
    state: CopyState = build_copy_graph(llm, inp, critic_llm).invoke({"attempt": 0})
    draft = state["draft"]
    report = state["report"]
    if state.get("problem"):  # the lint passed, but the critic found a fact or the voice wrong
        report = LintReport(
            (*report.issues, LintIssue(state.get("problem_rule", "human"), state["problem"])),
            report.word_count,
            report.reading_grade,
        )
    opening = news_sources(inp.research).get(draft.based_on.strip())
    body, page = state["body"], state.get("proof_content") if inp.proof else None
    if inp.proof and page is None and not inp.proof.reuse:
        body = drop_link_line(body, inp.proof.url)  # no page: an honest note, with no link
    if (
        inp.proof
        and not state.get("proof_none")
        and state.get("proof_tries")
        and not state.get("proof_passed")
    ):
        reason = (state.get("proof_problem") or "").lstrip(
            "- "
        ).strip() or "it could not be checked"
        report = LintReport(
            (*report.issues, LintIssue("proof_page", f"The proof page: {reason}")),
            report.word_count,
            report.reading_grade,
        )
    no_page = (
        state.get("proof_why") or "nothing_to_show"
        if inp.proof and page is None and not inp.proof.reuse
        else None
    )
    return CopyOutput(
        subject=draft.subject.strip(),
        body=body,
        snippets={
            "subject": draft.subject.strip(),
            "based_on": draft.based_on.strip(),
            "opening": opening,
            **({"fact_id": draft.fact_id} if draft.fact_id else {}),
            **({"proof_page_reason": no_page} if no_page else {}),
        },
        report=report,
        attempts=state["attempt"],
        proof=page.to_json() if page is not None and inp.proof else None,
        proof_token=inp.proof.token if page is not None and inp.proof else None,
        proof_reason=no_page,
    )


# ------------------------------------------------------------------ the operator's revisions


class _Revision(BaseModel):
    model_config = ConfigDict(extra="ignore")

    body: str

    @field_validator("body")
    @classmethod
    def _tidy(cls, value: str) -> str:
        return unwrap(re.sub(r"\n{3,}", "\n\n", value.replace("\r\n", "\n")).strip())


@dataclass(frozen=True)
class Revision:
    body: str  # the whole email again, footer included exactly as it was
    report: LintReport


def revise_email(
    llm: LlmClient,
    *,
    email: str,
    instructions: str,
    sender: dict[str, Any],
    research: dict[str, Any],
    subject: str,
    rules: LintRules,
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    keep_line: str | None = None,
) -> Revision:
    """Rewrite an email the way the operator asks; the legal footer is put back untouched.

    The operator's instructions win over the usual style rules, so the result is checked (and the
    report shown) but never rewritten again by the engine.
    """
    private = terms_of(sender)
    sender = for_prompt(sender)
    instructions = scrubbed(instructions, private)
    main, mark, footer = split_footer(email)
    main = scrubbed(main, private)
    if keep_line:  # the page's address is code's: the model never sees it, and it comes back
        main = drop_link_line(main, keep_line).strip()
    seeker = kind is WorkspaceKind.JOB_SEEKER
    seeker_prompts = seeker_for(track_of(sender))
    revised = ask(
        llm,
        seeker_prompts.SEEKER_REVISE_SYSTEM_PROMPT if seeker else prompts.REVISE_SYSTEM_PROMPT,
        (
            seeker_prompts.build_seeker_revise_user_prompt
            if seeker
            else prompts.build_revise_user_prompt
        )(email=main, instructions=instructions, research=research, sender=sender),
        _Revision,
    )
    leftover: list[str] = []
    if seeker:
        # What the engineer typed is theirs and may state anything; what the model added must be
        # in the profile. One rewrite with the reason, then the sentence is cut, else flagged.
        reasons = claim_issues(revised.body, sender, stated=instructions)
        if reasons:
            revised = ask(
                llm,
                seeker_prompts.SEEKER_REVISE_SYSTEM_PROMPT,
                seeker_prompts.build_seeker_revise_user_prompt(
                    email=main,
                    instructions=instructions,
                    research=research,
                    sender=sender,
                    fix="\n".join(f"- {r}" for r in reasons),
                    previous=revised.body,
                ),
                _Revision,
            )
            if claim_issues(revised.body, sender, stated=instructions):
                cut = remove_claims(revised.body, sender, stated=instructions)
                if cut is not None:
                    revised = _Revision(body=cut)
            leftover = claim_issues(revised.body, sender, stated=instructions)
    if private:
        revised = _Revision(body=scrubbed(revised.body, private))
    text = put_link_line(revised.body, keep_line) if keep_line else revised.body
    body = f"{text}{mark}{footer}" if mark else text
    report = lint(body=body, subject=subject, step=0, footer=footer.strip() or None, rules=rules)
    if leftover:
        report = LintReport(
            (*report.issues, *(LintIssue("sender_claim", why) for why in leftover)),
            report.word_count,
            report.reading_grade,
        )
    return Revision(body, report)
