"""A person's edit of their proof page for one company (no I/O).

The person's words win. Whatever they change is theirs: ``edited`` lists the top-level parts they
touched, and a rewrite of the note or the page keeps those parts as they are (a part they
emptied stays empty). The engine's own version is kept beside the edited one
(``stored["generated"]``) and "Start again from the engine's version" brings it back.

What a person may do: change, remove, reorder and add in every list (at most four pieces of work),
empty any optional part, and type their own addresses (https only, a public host name, shown as
that host). What they may not do: put markup, markdown or an address inside a text, say a thing is
verified, change the name of the person or the company. A statement about themselves that their
profile does not give is returned as a warning with the reason, never a refusal: they know where
they live.

The edit is a mapping of the parts to replace; a part that is not in it stays as it is.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Any

from outbound.domain.candidate import cut_clean
from outbound.domain.proof_grounding import clean_cut, own_link, real_host, sentences
from outbound.domain.proof_page import (
    LEGACY_NOTICED,
    MAX_ASK,
    MAX_DID,
    MAX_DONE_EDIT,
    MAX_FIGURE_LABEL,
    MAX_FIGURE_VALUE,
    MAX_FIGURES,
    MAX_LINK_DETAIL,
    MAX_LINKS_EDIT,
    MAX_LOOKING_FOR,
    MAX_MATCH,
    MAX_METRIC_LABEL,
    MAX_METRIC_VALUE,
    MAX_NOTICED,
    MAX_OPEN_ROLE_TITLE,
    MAX_OPEN_ROLES_EDIT,
    MAX_PROBLEM,
    MAX_RECORD,
    MAX_RECORD_LABEL,
    MAX_RECORD_UNIT,
    MAX_RECORD_VALUE,
    MAX_TECH,
    MAX_TECH_NAME,
    MAX_TEXT,
    MAX_TITLE,
    MAX_TRADEOFF,
    PARTS,
    Done,
    Figure,
    How,
    Link,
    OpenRole,
    ProofPageContent,
    ProofPageError,
    Record,
    RecordItem,
    kind_of,
    one_line,
    plain,
)
from outbound.domain.sender_claims import claim_issues

_META = ("generated",)


@dataclass(frozen=True)
class ClaimWarning:
    field: str
    text: str


@dataclass(frozen=True)
class Choice:
    """An achievement the person confirmed in their profile, cut to the page's limits."""

    n: int  # its place in the profile's list
    title: str
    text: str


def _title_of(clause: str) -> str:
    """The first clause as a title when it fits; else its start cut at a clause end (a comma, a
    semicolon, a full stop); else empty, for the person to write: half a phrase says something
    else ("... used by 200 people in its")."""
    said = " ".join(clause.split())
    if len(said) <= MAX_TITLE:
        return said.rstrip(" ,;:-")
    cut = cut_clean(said, MAX_TITLE)
    after = said[len(cut) :].lstrip()
    return cut if cut and after[:1] in (",", ";", ".") else ""


def choices(profile: Mapping[str, Any]) -> list[Choice]:
    """The profile's confirmed achievements as pieces of work: the title is the first clause, the
    text the whole line, each cut at a word to the limits."""
    found: list[Choice] = []
    for n, raw in enumerate(profile.get("case_studies") or []):
        line = " ".join(str(raw or "").split())
        if not line:
            continue
        first = (sentences(line) or [line])[0]
        title = _title_of(first.split(":")[0] if ":" in first else first)
        found.append(Choice(n, title, clean_cut(line, MAX_TEXT)))
    return found


# ------------------------------------------------------------------ small checks


# The texts the page already had: an older, longer text stays as it is (per request).
_KEPT: ContextVar[frozenset[str]] = ContextVar("proof_kept_texts", default=frozenset())


def _text(value: object, limit: int, what: str, field: str, *, required: bool = False) -> str:
    """Plain text within ``limit`` (a text the page already has may stay as long as it was); a
    person's over-long text is refused, naming the limit."""
    said = " ".join(str(value or "").split())
    if said in _KEPT.get():
        limit = max(limit, len(said))
    return plain(said, limit, what, required=required, field=field)


def _list(edit: Mapping[str, Any], key: str, limit: int, where: str = "") -> list[Any]:
    value = edit.get(key)
    if value is None:
        return []
    if not isinstance(value, Sequence) or isinstance(value, str):
        raise ProofPageError(f"{key} must be a list.", where + key)
    if len(value) > limit:
        raise ProofPageError(f"Keep {limit} or fewer in {key}.", where + key)
    return list(value)


def _link(
    item: Mapping[str, Any], offered: Mapping[str, Link], field: str, *, with_detail: bool = True
) -> Link:
    """An address the page already has (kept as it is) or one the person types: https, a public
    host, shown as that host."""
    url = str(item.get("url") or "").strip()
    detail = (
        _text(item.get("detail"), MAX_LINK_DETAIL, "Link detail", f"{field}.detail")
        if with_detail
        else ""
    )
    known = offered.get(url)
    if known is not None:
        label = one_line(item.get("label"), 60) or known.label
        return Link(label, known.url, detail if "detail" in item else known.detail)
    kept = own_link(url)
    if kept is None:
        raise ProofPageError(
            "A link must be an https address with a public host name (no address of a machine, "
            "no user or password, no unusual port).",
            f"{field}.url",
        )
    return Link(real_host(kept), kept, detail)


def _offered(current: ProofPageContent) -> dict[str, Link]:
    found: dict[str, Link] = {x.url: x for x in current.links}
    for d in current.done:
        if d.source:
            found.setdefault(d.source.url, d.source)
    if current.record and current.record.source:
        found.setdefault(current.record.source.url, current.record.source)
    for r in current.open_roles:
        found.setdefault(r.url, Link(r.title, r.url))
    return found


def _metric(raw: object, field: str) -> Figure | None:
    if not raw:
        return None
    if not isinstance(raw, Mapping):
        raise ProofPageError("A metric has a value and a label.", field)
    value = _text(raw.get("value"), MAX_METRIC_VALUE, "Metric value", f"{field}.value")
    label = _text(raw.get("label"), MAX_METRIC_LABEL, "Metric label", f"{field}.label")
    return Figure(value, label) if value and label else None


def _how(raw: object, field: str) -> How | None:
    if not raw:
        return None
    if not isinstance(raw, Mapping):
        raise ProofPageError("How has a problem, what was done and a trade-off.", field)
    how = How(
        _text(raw.get("problem"), MAX_PROBLEM, "Problem", f"{field}.problem"),
        _text(raw.get("did"), MAX_DID, "What was done", f"{field}.did"),
        _text(raw.get("tradeoff"), MAX_TRADEOFF, "Trade-off", f"{field}.tradeoff"),
    )
    return how if how else None


def _given(item: Mapping[str, Any], key: str, fallback: str) -> object:
    return item[key] if item.get(key) is not None else fallback


def _done(
    raw: Sequence[Mapping[str, Any]],
    current: ProofPageContent,
    profile: Mapping[str, Any],
    offered: Mapping[str, Link],
) -> tuple[Done, ...]:
    if not 1 <= len(raw) <= MAX_DONE_EDIT:
        raise ProofPageError(f"Keep one to {MAX_DONE_EDIT} things done.", "done")
    known = {c.n: c for c in choices(profile)}
    seen: set[int] = set()
    out: list[Done] = []
    for place, item in enumerate(raw):
        field = f"done[{place}]"
        index = item.get("index")
        old: Done | None = None
        if index is not None:
            if not isinstance(index, int) or not 0 <= index < len(current.done):
                raise ProofPageError(f"There is no item {index}.", f"{field}.index")
            if index in seen:
                raise ProofPageError("The same item is listed twice.", "done")
            seen.add(index)
            old = current.done[index]
        wanted = item.get("achievement")
        choice = known.get(wanted) if wanted is not None else None
        if wanted is not None and choice is None:
            raise ProofPageError("That achievement is not in the profile.", f"{field}.achievement")
        title = _text(
            _given(item, "title", choice.title if choice else ""),
            MAX_TITLE,
            f"Title {place + 1}",
            f"{field}.title",
            required=True,
        )
        text = _text(
            _given(item, "text", choice.text if choice else ""),
            MAX_TEXT,
            f"Text {place + 1}",
            f"{field}.text",
            required=True,
        )
        base = old or Done(title, text)
        source = base.source
        if "source" in item:
            raw_source = item["source"]
            source = (
                _link(raw_source, offered, f"{field}.source", with_detail=False)
                if raw_source
                else None
            )
        out.append(
            replace(
                base,
                title=title,
                text=text,
                source=source,
                source_kind=kind_of(source),
                match=(
                    _text(item.get("match"), MAX_MATCH, "Match", f"{field}.match")
                    if "match" in item
                    else base.match
                ),
                metric=_metric(item.get("metric"), f"{field}.metric")
                if "metric" in item
                else base.metric,
                how=_how(item.get("how"), f"{field}.how") if "how" in item else base.how,
            )
        )
    return tuple(out)


def _figures(raw: Sequence[Mapping[str, Any]]) -> tuple[Figure, ...]:
    out = []
    for n, item in enumerate(raw):
        value = _text(item.get("value"), MAX_FIGURE_VALUE, "Figure value", f"figures[{n}].value")
        label = _text(item.get("label"), MAX_FIGURE_LABEL, "Figure label", f"figures[{n}].label")
        if value and label:
            out.append(Figure(value, label))
    return tuple(out)


def _record(raw: object, offered: Mapping[str, Link]) -> Record | None:
    if not raw:
        return None
    if not isinstance(raw, Mapping):
        raise ProofPageError("A record has a unit and items.", "record")
    unit = _text(raw.get("unit"), MAX_RECORD_UNIT, "Record unit", "record.unit")
    items = []
    for n, item in enumerate(_list(raw, "items", MAX_RECORD, "record.")):
        label = _text(item.get("label"), MAX_RECORD_LABEL, "Label", f"record.items[{n}].label")
        value = _text(item.get("value"), MAX_RECORD_VALUE, "Value", f"record.items[{n}].value")
        if label and value:
            items.append(RecordItem(label, value))
    if not unit or not items:
        return None
    source = raw.get("source")
    link = _link(source, offered, "record.source", with_detail=False) if source else None
    return Record(unit, tuple(items), link)


# ------------------------------------------------------------------ the edit


def _claim_warnings(
    content: ProofPageContent, parts: Sequence[str], profile: Mapping[str, Any]
) -> list[ClaimWarning]:
    texts: list[tuple[str, str]] = []
    if "noticed" in parts:
        texts.append(("noticed", content.noticed))
    if "done" in parts:
        for n, d in enumerate(content.done):
            texts += [(f"done[{n}].title", d.title), (f"done[{n}].text", d.text)]
            texts.append((f"done[{n}].match", d.match))
            if d.how:
                texts += [
                    (f"done[{n}].how.problem", d.how.problem),
                    (f"done[{n}].how.did", d.how.did),
                    (f"done[{n}].how.tradeoff", d.how.tradeoff),
                ]
    for part, text in (("looking_for", content.looking_for), ("ask", content.ask)):
        if part in parts:
            texts.append((part, text))
    found: list[ClaimWarning] = []
    for where, text in texts:
        if text and (issues := claim_issues(text, profile)):
            found.append(ClaimWarning(where, issues[0]))
    return found


def _current_texts(c: ProofPageContent) -> set[str]:
    found = {c.noticed}
    for d in c.done:
        found |= {d.title, d.text, d.match}
        if d.how:
            found |= {d.how.problem, d.how.did, d.how.tradeoff}
    return {t for t in found if t}


def apply_edit(
    current: ProofPageContent, edit: Mapping[str, Any], profile: Mapping[str, Any]
) -> tuple[ProofPageContent, list[ClaimWarning]]:
    """``current`` with the parts of ``edit`` replaced, validated; the parts that changed join
    ``edited``. Raises ``ProofPageError`` naming the field. Returns the content and warnings."""
    offered = _offered(current)
    _KEPT.set(frozenset(_current_texts(current)))  # per request: a context variable, not shared
    new = current
    if "noticed" in edit:
        limit = LEGACY_NOTICED if str(edit["noticed"]).strip() == current.noticed else MAX_NOTICED
        said = _text(edit["noticed"], limit, "What you noticed", "noticed", required=True)
        new = replace(new, noticed=said)
        if said != current.noticed:  # the citations were for the words that were there
            new = replace(new, noticed_sources=())
    if "done" in edit:
        new = replace(
            new, done=_done(_list(edit, "done", MAX_DONE_EDIT) or [], current, profile, offered)
        )
    if "figures" in edit:
        new = replace(new, figures=_figures(_list(edit, "figures", MAX_FIGURES)))
    if "shared_tech" in edit:
        names = [
            _text(t, MAX_TECH_NAME, "Technology", f"shared_tech[{n}]")
            for n, t in enumerate(_list(edit, "shared_tech", MAX_TECH))
        ]
        new = replace(new, shared_tech=tuple(dict.fromkeys(n for n in names if n)))
    if "record" in edit:
        new = replace(new, record=_record(edit["record"], offered))
    if "looking_for" in edit:
        said = _text(edit["looking_for"], MAX_LOOKING_FOR, "Looking for", "looking_for")
        new = replace(new, looking_for=said)
    if "ask" in edit:
        ask = _text(edit["ask"], MAX_ASK, "Ask", "ask")
        new = replace(new, ask=ask)
    if "open_roles" in edit:
        roles = []
        for n, item in enumerate(_list(edit, "open_roles", MAX_OPEN_ROLES_EDIT)):
            title = _text(
                item.get("title"),
                MAX_OPEN_ROLE_TITLE,
                "Role title",
                f"open_roles[{n}].title",
                required=True,
            )
            link = _link({"url": item.get("url")}, offered, f"open_roles[{n}]", with_detail=False)
            roles.append(OpenRole(title, link.url))
        new = replace(new, open_roles=tuple(roles))
    if "links" in edit:
        new = replace(
            new,
            links=tuple(
                _link(item, offered, f"links[{n}]")
                for n, item in enumerate(_list(edit, "links", MAX_LINKS_EDIT))
            ),
        )
    if "facts_hidden" in edit:
        hidden = [str(k) for k in _list(edit, "facts_hidden", 10)]
        unknown = sorted(set(hidden) - {f.key for f in current.facts})
        if unknown:
            raise ProofPageError(f"Unknown fact(s): {', '.join(unknown)}.", "facts_hidden")
        new = replace(new, facts_hidden=tuple(sorted(set(hidden))))
    changed = [p for p in PARTS if _part(new, p) != _part(current, p)]
    # A page with no ask of its own shows a plain one, so emptying it is a change all the same.
    if "ask" in edit and not new.ask and "ask" not in (*changed, *current.edited):
        changed.append("ask")
    new = replace(new, edited=tuple(p for p in PARTS if p in {*current.edited, *changed}))
    return new, _claim_warnings(new, changed, profile)


def _part(content: ProofPageContent, name: str) -> Any:
    return getattr(content, name)


# ------------------------------------------------------------------ stored beside the engine's


def _engine(stored: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in stored.items() if k not in _META}


def stored_after_edit(old: Mapping[str, Any], new: ProofPageContent) -> dict[str, Any]:
    """The content to store after an edit: the edited content, and beside it the engine's
    version (kept from the first edit on, so it can be brought back)."""
    generated = old.get("generated") or _engine(old)
    return {**new.to_json(), "generated": generated}


def stored_after_rewrite(old: Mapping[str, Any] | None, written: dict[str, Any]) -> dict[str, Any]:
    """The content to store when the engine writes the page again. Parts the person edited (or
    removed) stay as they are; the rest is the new version. The new version is kept beside it
    as the engine's."""
    if not old:
        return written
    kept = ProofPageContent.from_json(old)
    if not kept.edited:
        return written
    fresh = ProofPageContent.from_json(written)
    merged = replace(fresh, edited=kept.edited, **{p: _part(kept, p) for p in kept.edited})
    if "noticed" in kept.edited:
        merged = replace(merged, noticed_sources=kept.noticed_sources)
    return {**merged.to_json(), "generated": written}


def stored_restored(old: Mapping[str, Any]) -> dict[str, Any] | None:
    """The engine's version again, with nothing marked edited; the engine's copy stays stored."""
    generated = old.get("generated")
    if not isinstance(generated, Mapping):
        return None
    content = replace(ProofPageContent.from_json(generated), edited=())
    return {**content.to_json(), "generated": dict(generated)}
