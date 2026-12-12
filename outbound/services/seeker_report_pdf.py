"""Draws a job seeker's report (``ReportData``) as a PDF with WeasyPrint.

Nothing here reaches the network: no remote image, no web font (a company's mark is its first
letter), and every colour comes from ``theme/theme.toml`` through ``domain/theme_tokens.py``.
Call it with the data already read: no database transaction is open while it draws.
"""

# ruff: noqa: E501  (HTML and CSS strings)
from __future__ import annotations

from collections.abc import Iterable
from html import escape
from urllib.parse import urlparse

from outbound.domain.seeker_report import RoleRow, initials
from outbound.domain.theme_tokens import REPORT
from outbound.services.seeker_report import (
    CompanyFile,
    EmailRow,
    NoteGroup,
    Person,
    ReportData,
    RoleCard,
)

_CSS = """
@page { size: A4; margin: 16mm 14mm 18mm; background: var(--bg);
  @bottom-left { content: "Job search report"; font: 8pt sans-serif; color: var(--muted); }
  @bottom-right { content: "Page " counter(page) " of " counter(pages);
    font: 8pt sans-serif; color: var(--muted); } }
@page :first { margin-top: 0; }
* { box-sizing: border-box; }
body { margin: 0; font: 9.5pt/1.45 "DejaVu Sans", sans-serif; color: var(--ink); background: var(--bg); }
a { color: var(--accent); text-decoration: none; }
h2 { font-size: 15pt; margin: 22pt 0 2pt; color: var(--ink); break-after: avoid; }
h3 { font-size: 10.5pt; margin: 12pt 0 4pt; break-after: avoid; }
.lead { color: var(--muted); margin: 0 0 8pt; break-after: avoid; }
.muted { color: var(--muted); }
.hero { background: var(--accent); color: var(--accent-ink); margin: 0 -14mm; padding: 16mm 14mm 22mm; }
.hero h1 { margin: 0 0 2pt; font-size: 26pt; }
.hero .sub { opacity: .9; font-size: 11pt; }
.chips { margin-top: 8pt; }
.chip { display: inline-block; border: 1px solid var(--accent-ink); border-radius: 10pt; padding: 1pt 8pt; margin: 0 4pt 4pt 0; font-size: 8.5pt; }
.tiles { display: flex; gap: 8pt; margin-top: -14mm; }
.tile { flex: 1; background: var(--card); border: 1px solid var(--line); border-radius: 8pt; padding: 8pt 10pt; }
.tile b { display: block; font-size: 24pt; line-height: 1.1; color: var(--accent); }
.tile span { color: var(--muted); font-size: 8.5pt; }
.steps { display: flex; flex-wrap: wrap; gap: 8pt; }
.step { width: 32.5%; background: var(--card); border: 1px solid var(--line); border-radius: 8pt; padding: 8pt; break-inside: avoid; }
.step .n { display: inline-block; width: 16pt; height: 16pt; border-radius: 8pt; background: var(--accent); color: var(--accent-ink); text-align: center; font-weight: bold; margin-bottom: 4pt; }
.cards { display: flex; flex-wrap: wrap; gap: 8pt; }
.card { width: 49%; background: var(--card); border: 1px solid var(--line); border-radius: 8pt; padding: 9pt; break-inside: avoid; }
.row { display: flex; align-items: center; gap: 7pt; }
.mark { width: 22pt; height: 22pt; border-radius: 6pt; background: var(--soft); color: var(--accent); text-align: center; font-weight: bold; line-height: 22pt; flex: none; }
.title { font-weight: bold; font-size: 10.5pt; }
.pill { display: inline-block; border-radius: 8pt; padding: 0 7pt; font-size: 8pt; font-weight: bold; background: var(--soft); color: var(--accent); }
.pill.g { background: var(--good-soft); color: var(--good); }
.pill.a { background: var(--warn-soft); color: var(--warn); }
.pill.r { background: var(--bad-soft); color: var(--bad); }
table { width: 100%; border-collapse: collapse; font-size: 8.5pt; background: var(--card); }
th { text-align: left; background: var(--soft); color: var(--muted); font-size: 7.5pt; text-transform: uppercase; padding: 4pt 6pt; }
td { padding: 4pt 6pt; border-bottom: 1px solid var(--line); vertical-align: top; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
table { break-before: avoid; }
.mail { background: var(--card); border: 1px solid var(--line); border-top: 3pt solid var(--good); border-radius: 8pt; padding: 9pt; margin: 8pt 0; }
.mail.check { border-top-color: var(--warn); }
.head { background: var(--bg); border-radius: 5pt; padding: 5pt 7pt; font-size: 8.5pt; margin: 5pt 0; }
.head i { display: inline-block; width: 42pt; font-style: normal; color: var(--muted); font-size: 7.5pt; text-transform: uppercase; }
.body { white-space: pre-wrap; font-size: 9pt; }
.quote { white-space: pre-wrap; background: var(--bg); border-left: 2pt solid var(--accent); padding: 5pt 8pt; margin: 3pt 0 6pt; font-size: 9pt; }
.why { background: var(--warn-soft); color: var(--warn); border-radius: 5pt; padding: 4pt 7pt; margin: 4pt 0; font-size: 8.5pt; }
.todo { background: var(--card); border: 1px solid var(--line); border-radius: 8pt; padding: 8pt 10pt; margin: 6pt 0; break-inside: avoid; }
.file { background: var(--card); border: 1px solid var(--line); border-radius: 8pt; padding: 9pt; margin: 8pt 0; }
.bar { display: inline-block; width: 50pt; height: 5pt; background: var(--line); border-radius: 3pt; vertical-align: middle; }
.bar i { display: block; height: 5pt; background: var(--accent); border-radius: 3pt; }
.lbl { font-weight: bold; font-size: 7.5pt; text-transform: uppercase; color: var(--accent); margin: 8pt 0 2pt; break-after: avoid; }
ul { margin: 2pt 0 4pt; padding-left: 14pt; }
.foot { margin-top: 24pt; color: var(--muted); font-size: 8pt; text-align: center; }
"""


def _e(value: object) -> str:
    return escape(str(value or ""), quote=True)


def _href(url: str) -> str:
    """Only a web address is made a link."""
    parsed = urlparse(url or "")
    return _e(url) if parsed.scheme in ("http", "https") and parsed.netloc else ""


def _link(url: str, text: str) -> str:
    href = _href(url)
    return f'<a href="{href}">{_e(text)}</a>' if href else _e(text)


def _site(domain: str) -> str:
    return f"https://{domain}" if domain else ""


def _mark(name: str) -> str:
    return f'<span class="mark">{_e(initials(name))}</span>'


def _person(p: Person | None) -> str:
    if p is None:
        return ""
    who = _link(p.linkedin, p.name)
    return f"{who}{f' <span class=muted>({_e(p.title)})</span>' if p.title else ''}"


def _place(r: RoleRow) -> str:
    if r.place:
        return r.place
    return "Remote" if r.remote == "yes" else "Place not stated"


def _hero(d: ReportData) -> str:
    chips = [*d.roles_sought[:6]]
    if d.location:
        chips.append(f"Based in {d.location}")
    if d.notice:
        chips.append(f"Notice: {d.notice}")
    tools = "".join(f'<span class="chip">{_e(t)}</span>' for t in d.tools)
    tiles = "".join(
        f"<div class=tile><b>{n}</b><span>{_e(label)}</span></div>" for n, label in d.tiles
    )
    return (
        f'<div class="hero"><div class="sub">Job search report, {d.generated:%-d %B %Y}</div>'
        f"<h1>{_e(d.name)}</h1>"
        f'<div class="chips">{"".join(f"<span class=chip>{_e(c)}</span>" for c in chips)}</div>'
        f'<div class="chips">{tools}</div></div><div class="tiles">{tiles}</div>'
    )


def _steps(d: ReportData) -> str:
    if not d.steps:
        return ""
    items = "".join(
        f'<div class="step"><span class="n">{i}</span><div>{_e(s)}</div></div>'
        for i, s in enumerate(d.steps, 1)
    )
    return f'<h2>This week</h2><p class="lead">In this order.</p><div class="steps">{items}</div>'


def _cards(cards: Iterable[RoleCard]) -> str:
    out = []
    for c in cards:
        r = c.role
        tone = "g" if c.closeness == "Best match" else ""
        who = f'<div class="muted">Contact: {_person(c.contact)}</div>' if c.contact else ""
        out.append(
            f'<div class="card"><div class="row">{_mark(r.company)}<div>'
            f'<div class="muted">{_e(r.company)}</div>'
            f'<div class="title">{_link(r.url, r.title)}</div></div></div>'
            f'<div style="margin-top:4pt"><span class="pill {tone}">{_e(c.closeness)}</span> '
            f'<span class="muted">{_e(_place(r))}</span></div>'
            f'<div style="margin-top:3pt">{_e(r.why)}</div>{who}</div>'
        )
    return "".join(out)


def _roles(d: ReportData) -> str:
    if not d.roles:
        return (
            "<h2>Open roles</h2><p class=lead>No open role in your field was found yet. "
            "The search checks each company's own job board again every few days.</p>"
        )
    body = "".join(
        f"<tr><td>{_e(r.company)}</td><td>{_link(r.url, r.title)}</td>"
        f"<td>{_e(_place(r))}</td><td>{_e(r.published)}</td>"
        f"<td><span class='pill {'g' if r.strength == 3 else ''}'>"
        f"{'Best' if r.strength == 3 else 'Related'}</span></td></tr>"
        for r in d.roles
    )
    best = (
        f"<h2>Best open roles</h2><p class=lead>Checked against your profile today, strongest "
        f"first, then the places that suit you.</p><div class=cards>{_cards(d.cards)}</div>"
        if d.cards
        else ""
    )
    return (
        f"{best}<h2>Every open role in your field ({len(d.roles)})</h2>"
        "<table><thead><tr><th>Company</th><th>Role</th><th>Place</th><th>Posted</th><th></th></tr></thead>"
        f"{body}</table>"
    )


def _email(e: EmailRow) -> str:
    ready = e.badge == "Ready"
    why = "".join(f'<div class="why">{_e(r)}</div>' for r in e.reasons)
    proof = f"<div><i>Proof</i>{_link(e.proof_url, e.proof_words)}</div>" if e.proof_words else ""
    return (
        f'<div class="mail {"" if ready else "check"}"><div class="row">{_mark(e.company)}'
        f'<div class="title">{_link(_site(e.domain), e.company)}</div>'
        f'<span class="pill {"g" if ready else "a"}">{_e(e.badge)}</span></div>{why}'
        f'<div class="head"><div><i>To</i>{_e(e.to_name)}, {_e(e.to_title)}</div>'
        f"<div><i>Address</i>{_e(e.to_address)}</div><div><i>Subject</i>{_e(e.subject)}</div>"
        f"{proof}</div><div class=body>{_e(e.body)}</div></div>"
    )


def _emails(d: ReportData) -> str:
    if not d.emails:
        return ""
    ready = sum(1 for e in d.emails if e.badge == "Ready")
    return (
        f"<h2>Emails waiting for your approval ({len(d.emails)})</h2>"
        f'<p class="lead">{ready} marked Ready, {len(d.emails) - ready} to check first. '
        "Approve them in the app, under Approve.</p>" + "".join(_email(e) for e in d.emails)
    )


def _notes(groups: Iterable[NoteGroup]) -> str:
    out = []
    for g in groups:
        rows = "".join(
            f"<h3>{_person(n.person)}</h3><div class=lbl>Connection note</div>"
            f"<div class=quote>{_e(n.note)}</div><div class=lbl>After they accept</div>"
            f"<div class=quote>{_e(n.message)}</div>"
            for n in g.notes
        )
        out.append(
            f'<div class="todo"><div class="row">{_mark(g.company)}'
            f'<div class="title">{_link(_site(g.domain), g.company)}</div></div>{rows}</div>'
        )
    if not out:
        return ""
    return (
        "<h2>LinkedIn notes drafted</h2><p class=lead>The best placed person at each company "
        "first. Copy a note into LinkedIn, then mark it sent in the app.</p>" + "".join(out)
    )


def _gaps(d: ReportData) -> str:
    if not d.gaps:
        return (
            "<h2>Profile check</h2><p class=lead>Nothing to fix: your profile has what the "
            "notes need.</p>"
        )
    items = "".join(
        f'<div class="todo"><b>{_e(g.what)}</b><div>{_e(g.why)}</div>'
        f'<div class="muted">Where: {_e(g.where)}</div></div>'
        for g in d.gaps
    )
    return f"<h2>Profile check</h2><p class=lead>Fix these first: every note uses them.</p>{items}"


_VERDICT = {"met": ("Yes", "g"), "not_met": ("No", "r")}


def _file(f: CompanyFile) -> str:
    crit = "".join(
        f'<span class="pill {_VERDICT.get(c.verdict, ("Not known", "a"))[1]}">'
        f"{_VERDICT.get(c.verdict, ('Not known', 'a'))[0]}: {_e(c.text)}</span> "
        for c in f.criteria
    )
    hooks = (
        f"<div class=lbl>Talking points</div><ul>{''.join(f'<li>{_e(h)}</li>' for h in f.hooks)}</ul>"
        if f.hooks
        else ""
    )
    news = (
        "<div class=lbl>Recent news</div><ul>"
        + "".join(
            f"<li>{_e(n.text)} {_link(n.url, 'source') if n.url else ''} "
            f"<span class=muted>{_e(n.date)}</span></li>"
            for n in f.news
        )
        + "</ul>"
        if f.news
        else ""
    )
    people = (
        "<div class=lbl>People found</div><ul>"
        + "".join(f"<li>{_person(p)}</li>" for p in f.people)
        + "</ul>"
        if f.people
        else ""
    )
    roles = (
        "<div class=lbl>Open roles in your field</div><ul>"
        + "".join(
            f"<li>{_link(r.url, r.title)} <span class=muted>{_e(_place(r))}</span></li>"
            for r in f.roles
        )
        + "</ul>"
        if f.roles
        else ""
    )
    fit = f.fit or 0
    return (
        f'<div class="file"><div class="row">{_mark(f.name)}<div class="title">'
        f"{_link(_site(f.domain), f.name)}</div>"
        f'<span class="bar"><i style="width:{fit}%"></i></span><span class="muted">fit {fit}</span>'
        f'<span class="pill">{_e(f.status)}</span></div>'
        f"<p>{_e(f.summary)}</p>{f'<div>{crit}</div>' if crit else ''}{hooks}{news}{people}{roles}</div>"
    )


def _companies(d: ReportData) -> str:
    out = [
        f"<h2>Company files ({len(d.files)})</h2><p class=lead>Companies that fit, best fit "
        "first, with what the research found.</p>",
        *(_file(f) for f in d.files),
    ]
    if d.screened_out:
        rows = "".join(
            f"<tr><td>{_link(_site(s.domain), s.name)}</td><td>{s.fit if s.fit is not None else ''}</td>"
            f"<td>{_e(s.reason)}</td></tr>"
            for s in d.screened_out
        )
        out.append(
            f"<h2>Screened out ({len(d.screened_out)})</h2><p class=lead>Researched, then set "
            f"aside, with the reason.</p><table><thead><tr><th>Company</th><th>Fit</th><th>Why</th></tr></thead>{rows}</table>"
        )
    if d.passed_on:
        rows = "".join(
            f"<tr><td>{_link(_site(p.domain), p.name)}</td><td>{p.score if p.score is not None else ''}</td>"
            f"<td>{_e(p.reason)}</td></tr>"
            for p in d.passed_on
        )
        out.append(
            f"<h2>Companies the search passed on ({len(d.passed_on)})</h2><p class=lead>Looked at "
            f"and judged a poor fit before any research.</p><table><thead><tr><th>Company</th><th>Score</th><th>Why</th></tr></thead>{rows}</table>"
        )
    return "".join(out)


def report_html(d: ReportData) -> str:
    app = f' <a href="{_href(d.app_url)}">Open your workspace</a>.' if _href(d.app_url) else ""
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f"<title>Job search report, {_e(d.name)}</title>"
        f"<style>:root{{{REPORT}}}{_CSS}</style></head><body>"
        + _hero(d)
        + _steps(d)
        + _roles(d)
        + _emails(d)
        + _notes(d.notes)
        + _gaps(d)
        + _companies(d)
        + f'<div class="foot">Made on {d.generated:%-d %B %Y} from your Outbound workspace.{app} '
        "Facts come from public pages: check one before you rely on it.</div></body></html>"
    )


def _no_fetch(url: str, *args: object, **kwargs: object) -> dict[str, object]:
    raise ValueError("the report never fetches anything")


def render_pdf(d: ReportData) -> bytes:
    """The report as PDF bytes. WeasyPrint is imported here: it needs the system's pango."""
    from weasyprint import HTML  # type: ignore[import-untyped]

    pdf: bytes = HTML(string=report_html(d), url_fetcher=_no_fetch).write_pdf()
    return pdf
