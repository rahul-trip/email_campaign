"""The public proof-of-work page ("Thread"), as plain server-made HTML: no script, no image, no
form. One module holds the template and its style, so the page's content security policy can name
the style by hash; the page's one other request is its font, from this server (``FONT_PATH``).

The design pairs what the company is building (left, teal) with what the person has built (right,
the accent). One column on a phone, where the third and fourth piece of work and the public record
fold; three columns from 48rem, where the folds stand open. Every part but the observation and one
piece of work is optional and leaves no gap. Light and dark follow ``prefers-color-scheme``. The
colours come from ``theme/theme.toml`` (``scripts/theme.py`` writes them into
``outbound/domain/theme_tokens.py``); none is written here.

Everything printed is escaped. A link is printed only when it is an http(s) address, as an anchor
with ``rel="nofollow noopener noreferrer"``.

The web app's editor has its own preview (``web4/src/pages/proof/Preview.tsx``). It does not share
``STYLE``, so check it when the markup here changes.
"""

# ruff: noqa: E501  (the stylesheet is hashed into the CSP, so it stays as written, line by line)
from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass
from html import escape
from pathlib import Path
from urllib.parse import quote

from outbound.domain import theme_tokens as theme
from outbound.domain.enums import Track
from outbound.domain.proof_grounding import real_host as real
from outbound.domain.proof_page import (
    ASK_DEFAULT,
    Done,
    Fact,
    Figure,
    Link,
    OpenRole,
    ProofPageContent,
    safe_url,
)

# The page's one font, a renamed subset of Source Serif 4 (SIL OFL 1.1, static/OFL.txt beside it).
# The address names a version and is cached for good: a changed file gets a new name.
FONT_PATH = "/fonts/outbound-page-serif.v1.woff2"
FONT = (Path(__file__).parent / "static" / "outbound-page-serif.v1.woff2").read_bytes()
FONT_HEADERS = {
    "Cache-Control": "public, max-age=31536000, immutable",
    "X-Content-Type-Options": "nosniff",
}

_STYLE = r"""@font-face{font-family:"Outbound Page Serif";src:url(/fonts/outbound-page-serif.v1.woff2) format("woff2");font-weight:400 600;font-style:normal;font-display:swap}
@font-face{font-family:"Page Serif Fallback";src:local("Georgia");size-adjust:100.8%;ascent-override:102.7%;descent-override:33.2%;line-gap-override:0%}
:root{color-scheme:light dark;@LIGHT@--serif:"Outbound Page Serif","Page Serif Fallback",Georgia,"Times New Roman",serif;--sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;--mono:ui-monospace,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace}
@media (prefers-color-scheme:dark){:root{@DARK@}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:1rem/1.55 var(--sans);font-synthesis:none;overflow-wrap:anywhere}
.page{max-width:62rem;margin:0 auto;padding:1.5rem 1.25rem 1.25rem}
.n1,.n2,.n3,p,ol,dl,dd,dt,ul{margin:0;padding:0}
ol,ul{list-style:none}
.lab,.n2{color:var(--muted);font:600 .75rem/1.4 var(--sans);letter-spacing:.09em;text-transform:uppercase}
a{color:var(--me);text-underline-offset:.2em;text-decoration-thickness:1px}
a:focus-visible,summary:focus-visible{outline:2px solid var(--me);outline-offset:3px;border-radius:.25rem}
.src{font:400 .8125rem/1.5 var(--mono)}
.for{color:var(--muted);font-size:.9375rem;line-height:1.45}
.for b{color:var(--them);font-weight:600}
.for::before{content:"";display:inline-block;width:1.5rem;height:1px;margin-right:.5rem;vertical-align:middle;background:var(--them)}
.n1{margin-top:.625rem;font:500 2.25rem/1.1 var(--serif);letter-spacing:-.015em;text-wrap:balance}
.role{margin-top:.5rem;color:var(--ink-2);font-size:1.0625rem;line-height:1.4}
.want{margin-top:.25rem;font-size:1.0625rem;line-height:1.4}
.want b{font-weight:600}
.figs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.75rem 1.5rem;margin-top:.875rem}
.figs div{display:flex;flex-direction:column-reverse;justify-content:flex-end;max-width:11rem}
.figs dd{font:500 1.625rem/1.1 var(--serif);font-variant-numeric:lining-nums tabular-nums}
.figs dt{margin-top:.125rem;color:var(--muted);font-size:.8125rem;line-height:1.35}
.band{margin-top:1rem;padding-top:1rem;border-top:1px solid var(--line)}
.band>.n2{margin-bottom:.5rem}
.lede{max-width:40rem;font:400 1.125rem/1.5 var(--serif);text-wrap:pretty}
.read{display:flex;flex-wrap:wrap;gap:.125rem 1rem;margin-top:.5rem;color:var(--muted);font-size:.8125rem}
.thread{margin-top:1.25rem}
.heads{display:none}
.item{padding:1rem 0;border-top:1px solid var(--line)}
.row{position:relative;padding-left:1.5rem}
.wire{display:none}
.theirs,.mine{position:relative}
.theirs p{margin-top:.125rem;color:var(--them);font:400 1.0625rem/1.4 var(--serif)}
.theirs::before,.mine::before{content:"";position:absolute;left:-1.5rem;top:.25rem;width:.5625rem;height:.5625rem;border-radius:50%;background:var(--them)}
.mine::before{background:var(--me)}
.theirs::after{content:"";position:absolute;left:-1.25rem;top:.8125rem;bottom:-1rem;width:1px;background:linear-gradient(var(--them),var(--me))}
.theirs+.wire+.mine{margin-top:.75rem}
.n3{margin-top:.125rem;font:600 1.25rem/1.25 var(--serif);letter-spacing:-.005em;text-wrap:balance}
.metric{display:flex;align-items:baseline;gap:.625rem;margin-top:.5rem}
.metric b{flex:none;color:var(--me);font:500 2.125rem/1 var(--serif);font-variant-numeric:lining-nums;letter-spacing:-.02em}
.metric span{max-width:22rem;color:var(--ink-2);font-size:.875rem;line-height:1.4}
.say{margin-top:.5rem;max-width:38rem;color:var(--ink-2)}
.ev{display:inline-flex;align-items:center;gap:.5rem;max-width:100%;margin-top:.75rem;padding:.3125rem .75rem;border:1px solid var(--me);border-radius:1.125rem;font:500 .8125rem/1.4 var(--mono);text-decoration:none}
.ev:hover{background:var(--me);color:var(--bg)}
.ev b{flex:none;white-space:nowrap;font:600 .6875rem/1 var(--sans);letter-spacing:.09em;text-transform:uppercase}
.ar{width:.625rem;height:.625rem;flex:none;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.once{padding:.75rem 0 0;border-top:1px solid var(--line);color:var(--muted);font-size:.8125rem}
details{max-width:38rem}
.how{margin-top:.625rem}
summary{display:flex;width:fit-content;max-width:100%;align-items:baseline;gap:.5rem;cursor:pointer;color:var(--me);font:600 .875rem/1.45 var(--sans);list-style:none}
summary::-webkit-details-marker{display:none}
summary::before{content:"+";flex:none;display:inline-grid;place-items:center;width:1.125rem;height:1.125rem;border:1px solid currentColor;border-radius:50%;font:500 .875rem/1 var(--mono)}
details[open]>summary::before{content:"\2212"}
.steps{display:grid;gap:.625rem;margin-top:.75rem;padding-left:1rem;border-left:1px solid var(--line)}
.steps dt{color:var(--muted);font:600 .6875rem/1.4 var(--sans);letter-spacing:.09em;text-transform:uppercase}
.steps dd{margin-top:.125rem;color:var(--ink-2);font-size:.9375rem;line-height:1.5}
.fold{max-width:none}
.fold>summary{color:var(--ink);font:600 1.0625rem/1.3 var(--serif)}
.fold>summary::before{color:var(--me)}
.fold>summary small{display:block;color:var(--muted);font:400 .8125rem/1.4 var(--sans)}
.fold>.row,.fold>dl,.fold>ul{margin-top:.875rem}
.fold .n3{display:none}
.tech{display:flex;flex-wrap:wrap;gap:.375rem .5rem}
.tech li{padding:.125rem .625rem;border-radius:.25rem;background:var(--chip);font:500 .875rem/1.5 var(--mono)}
.note{margin-top:.5rem;color:var(--muted);font-size:.8125rem}
.rec{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.75rem 1.5rem}
.rec div{display:flex;flex-direction:column-reverse;justify-content:flex-end}
.rec dd{font:500 1.5rem/1.1 var(--serif);font-variant-numeric:lining-nums tabular-nums}
.rec dt{margin-top:.125rem;color:var(--ink-2);font-size:.875rem;line-height:1.35}
.ask{display:grid;gap:.625rem}
.ask dt{color:var(--muted);font-size:.8125rem}
.ask dd{font:400 1.0625rem/1.45 var(--serif)}
.ask .src{margin-left:.25rem}
.links{display:grid;gap:.5rem}
.links li{display:grid;grid-template-columns:4.75rem minmax(0,1fr);gap:.75rem;align-items:baseline}
.links a{font:400 .875rem/1.5 var(--mono)}
.links small{display:block;color:var(--muted);font-size:.8125rem;line-height:1.4}
.links+.fold{margin-top:.75rem}
.fold>summary.plain{color:var(--me);font:600 .875rem/1.45 var(--sans)}
.none{min-height:100vh;display:grid;place-content:center;text-align:center}
.none .want{color:var(--ink-2)}
footer{margin-top:1.125rem;padding-top:.875rem;border-top:1px solid var(--line);color:var(--muted);font-size:.8125rem}
footer a{color:inherit;margin-left:.5rem}
@media (min-width:48rem){
.page{padding:2.5rem 2.5rem 1.75rem}
.top{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:1.5rem 3rem;align-items:end}
.n1{font-size:3rem}
.figs{display:flex;margin:0 0 .25rem;gap:1rem 2.25rem;justify-content:flex-end}
.figs dd{font-size:2rem}
.band,.heads,.row,.once{display:grid;grid-template-columns:minmax(0,16rem) 3.5rem minmax(0,1fr)}
.band{margin-top:1.125rem;padding-top:1.125rem}
.band>.n2{margin:0;padding-top:.25rem}
.band>div,.once>span{grid-column:3}
.lede{font-size:1.25rem}
.thread{margin-top:1.5rem}
.heads{padding-bottom:.625rem}
.heads .c{color:var(--them)}
.heads .m{grid-column:3;color:var(--me)}
.item{padding:1.125rem 0}
.row{padding-left:0}
.row .lab{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.theirs::before,.theirs::after,.mine::before{content:none}
.theirs p{margin:.125rem 0 0;font-size:1.0625rem;text-wrap:balance}
.wire{display:block;position:relative;height:1px;margin:.8125rem .625rem 0;background:linear-gradient(90deg,var(--them),var(--me))}
.wire::before{content:"";position:absolute;left:-.25rem;top:-.25rem;width:.5625rem;height:.5625rem;border-radius:50%;background:var(--them)}
.wire::after{content:"";position:absolute;right:0;top:-.25rem;width:.5625rem;height:.5625rem;border-top:1px solid var(--me);border-right:1px solid var(--me);transform:rotate(45deg)}
.mine,.theirs+.wire+.mine{grid-column:3;margin:0}
.n3{margin:0;font-size:1.375rem}
.rec{grid-template-columns:repeat(4,minmax(0,1fr))}
.ask{grid-template-columns:repeat(2,minmax(0,1fr));gap:.625rem 2rem}
.ask .wide{grid-column:1 / -1}
}
@supports selector(::details-content){@media (min-width:48rem){
.wide::details-content{display:block;content-visibility:visible}
.wide>summary{display:none}
.fold .n3{display:block}
.wide>.row{display:grid;margin-top:0}
.wide>dl{margin-top:0}
}}
@media print{
:root{@PRINT@}
.page{padding:0;max-width:none}
.item,.band{break-inside:avoid}
details::details-content{display:block;content-visibility:visible}
summary{display:none}
.fold .n3{display:block}
}
"""


def build_style(light: str, dark: str, print_: str) -> str:
    """The page's stylesheet with its colours: CSS declarations from ``theme/theme.toml``, made
    by ``scripts/theme.py`` into ``outbound/domain/theme_tokens.py``."""
    return _STYLE.replace("@LIGHT@", light).replace("@DARK@", dark).replace("@PRINT@", print_)


STYLE = build_style(theme.PROOF_LIGHT, theme.PROOF_DARK, theme.PROOF_PRINT)
STYLE_HASH = "sha256-" + base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()

CSP = (
    f"default-src 'none'; style-src '{STYLE_HASH}'; font-src 'self'; img-src 'none'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)

HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
}

_REL = 'rel="nofollow noopener noreferrer"'
_ARROW = '<svg class="ar" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 9l6-6M4 3h5v5"/></svg>'
_ORDER = ("first", "second", "third", "fourth")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_LONG_COMPANY = 28  # a longer name would not fit the column headings
_LONG_ADDRESS = 48  # a longer address is shown as its host
_YEARS_OF = re.compile(r",? ?[\d.+]+ years? of experience$")


def _e(value: str) -> str:
    return escape(value, quote=True)


def _shown(url: str) -> str:
    """An address as it reads on the page: no scheme, no www, no trailing slash; a long one is
    its host."""
    said = url.split("://", 1)[-1].removeprefix("www.").rstrip("/")
    return said if len(said) <= _LONG_ADDRESS else f"{said.split('/')[0]}/…"


def _anchor(url: str, text: str | None = None, css: str = "") -> str:
    """A link, or only its words when the address is not http(s)."""
    safe = safe_url(url)
    if safe is None:
        return _e(text or "")
    klass = f' class="{css}"' if css else ""
    return f'<a{klass} href="{_e(safe)}" {_REL}>{_e(text or _shown(safe))}</a>'


def _document(title: str, body: str) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex, nofollow, noarchive">'
        '<meta name="referrer" content="no-referrer">'
        f"<title>{_e(title)}</title><style>{STYLE}</style></head><body>{body}</body></html>"
    )


def render_not_found() -> str:
    """The one answer for every address that is not a published page: the same for a wrong
    address, a draft, a withdrawn page and a closed workspace."""
    return _document(
        "Page not available",
        '<main class="page none"><h1 class="n1">This page is not available</h1>'
        '<p class="want">The address may be wrong, or the page may have been taken down.</p>'
        "</main>",
    )


# ------------------------------------------------------------------ what goes where


@dataclass(frozen=True)
class _Plan:
    """The content's parts that are not printed as stored (``web4/src/pages/proof/model.ts`` plans the preview)."""

    role: str
    figures: tuple[Figure, ...]
    notes: tuple[tuple[str, str], ...]  # "Overlap hours", "Notice period": beside the ask
    github: str  # the account's plain facts, for a page whose links do not say them
    ask: str


def _plan(c: ProofPageContent) -> _Plan:
    facts = {f.key: f for f in c.shown_facts}
    figures = c.figures
    said_years = any("year" in f.label.lower() for f in figures)
    years = facts.get("years")
    # A page written before there were figures: its years fact takes the figure's place.
    if years and not figures and "figures" not in c.edited and years.text not in c.headline:
        value, _, label = years.text.partition(" ")
        if label and len(value) <= 6:
            figures = (Figure(value, label),)
    # The years are said once: as a figure, or in the role line.
    role = _YEARS_OF.sub("", c.headline) if said_years or "figures" in c.edited else c.headline
    detailed = any("github" in real(x.url) and x.detail for x in c.links)
    github = [facts[k].text for k in ("github_since", "github_repos") if k in facts]
    return _Plan(
        role=role,
        figures=figures,
        notes=tuple(_note(facts[k]) for k in ("overlap_hours", "notice_period") if k in facts),
        github="" if detailed else ", ".join(github),
        # An old page has no ask, and gets the plain one. A person who emptied it gets none.
        ask=c.ask or ("" if "ask" in c.edited else ASK_DEFAULT),
    )


def _note(fact: Fact) -> tuple[str, str]:
    label, _, text = fact.text.partition(": ")
    return (label, text) if text else ("Also", label)


def _date(value: str) -> str:
    """ "2026-10-02" as "2 Oct 2026"; anything else as it is."""
    parts = value.split("-")
    if (
        not all(p.isdigit() for p in parts)
        or not 2 <= len(parts) <= 3
        or not 1 <= int(parts[1]) <= 12
    ):
        return value
    month = f"{_MONTHS[int(parts[1]) - 1]} {parts[0]}"
    return f"{int(parts[2])} {month}" if len(parts) == 3 else month


def _label(link: Link) -> str:
    """The small word beside an address: "GitHub (github.com/x)" is "GitHub", and an address the
    person typed (its label is its host) is "Link", so nothing is said twice."""
    said = link.label.split(" (")[0]
    return "Link" if said.lower().removeprefix("www.") in (real(link.url), link.url) else said


def _split_links(c: ProofPageContent) -> tuple[list[Link], list[Link]]:
    """Up to three links are all shown. Of more, the person's site and GitHub accounts are shown
    and the rest fold; a list the person put in order shows its first three."""
    links = list(c.links)
    if len(links) <= 3:
        return links, []
    main = [x for x in links if _label(x) in ("Website", "GitHub")][:3]
    if "links" in c.edited or not main:
        main = links[:3]
    return main, [x for x in links if x not in main]


# ------------------------------------------------------------------ the parts


def _band(title: str, inner: str) -> str:
    return f'<section class="band"><h2 class="n2">{title}</h2><div>{inner}</div></section>'


def _top(c: ProofPageContent, plan: _Plan) -> str:
    figures = "".join(
        f"<div><dt>{_e(f.label)}</dt><dd>{_e(f.value)}</dd></div>" for f in plan.figures
    )
    return (
        f'<header class="top"><div><p class="for">Written for <b>{_e(c.company)}</b></p>'
        f'<h1 class="n1">{_e(c.person)}</h1>'
        + (f'<p class="role">{_e(plan.role)}</p>' if plan.role else "")
        + (f'<p class="want"><b>Looking for:</b> {_e(c.looking_for)}</p>' if c.looking_for else "")
        + "</div>"
        + (f'<dl class="figs">{figures}</dl>' if figures else "")
        + "</header>"
    )


def _noticed(c: ProofPageContent) -> str:
    cites = " ".join(
        _anchor(n.url, f"{n.host}, {_date(n.date)}" if n.date else n.host, "src")
        for n in c.noticed_sources
    )
    read = f'<p class="read">Read at {cites}</p>' if cites else ""
    return _band("What I noticed", f'<p class="lede">{_e(c.noticed)}</p>{read}')


@dataclass(frozen=True)
class _Words:
    """The headings that differ by the person's track."""

    theirs: str
    theirs_long: str
    mine: str
    how: str
    shared: str


_WORDS = {
    Track.ENGINEERING: _Words(
        "{} is building",
        "You are building",
        "I have built",
        "How it was built",
        "Named in their stack and in my own work.",
    ),
    Track.CORPORATE: _Words(
        "At {}",
        "At your company",
        "What I have done",
        "How I did it",
        "Named by them and in my own work.",
    ),
}


def _work(d: Done, head: str, repeated: set[str], words: _Words) -> str:
    theirs = (
        f'<div class="theirs"><span class="lab">{head}</span><p>{_e(d.match)}</p></div>'
        '<span class="wire" aria-hidden="true"></span>'
        if d.match
        else ""
    )
    metric = (
        f'<p class="metric"><b>{_e(d.metric.value)}</b><span>{_e(d.metric.label)}</span></p>'
        if d.metric
        else ""
    )
    steps = "".join(
        f"<div><dt>{label}</dt><dd>{_e(text)}</dd></div>"
        for label, text in (
            ("The problem", d.how.problem if d.how else ""),
            ("What I did", d.how.did if d.how else ""),
            ("The trade-off", d.how.tradeoff if d.how else ""),
        )
        if text
    )
    how = (
        f'<details class="how"><summary>{words.how}</summary><dl class="steps">{steps}</dl>'
        "</details>"
        if steps
        else ""
    )
    # An achievement of one line is its own title and text: it is said once.
    say = f'<p class="say">{_e(d.text)}</p>' if d.text != d.title else ""
    evidence = ""
    if d.source and d.source.url not in repeated and (url := safe_url(d.source.url)):
        kind = "Code" if d.source_kind == "code" else "Write-up"
        evidence = f'<p><a class="ev" href="{_e(url)}" {_REL}><b>{kind}</b>{_e(_shown(url))}{_ARROW}</a></p>'
    return (
        f'<div class="row">{theirs}<div class="mine"><span class="lab">{words.mine}</span>'
        f'<h3 class="n3">{_e(d.title)}</h3>{metric}{say}{how}{evidence}'
        "</div></div>"
    )


def _once(url: str, c: ProofPageContent) -> str:
    """An address two or more pieces of work share is said once, under them."""
    at = [n for n, d in enumerate(c.done) if d.source and d.source.url == url]
    if len(at) == len(c.done):
        lead = {2: "Both are", 3: "All three are"}.get(len(at), "All four are")
    else:
        names = [_ORDER[n] for n in at]
        lead = f"The {', '.join(names[:-1])} and {names[-1]} are"
    source = c.done[at[0]]
    where = "in the code at" if source.source_kind == "code" else "written up at"
    return f'<p class="once"><span>{lead} {where} {_anchor(url)}.</span></p>'


def _thread(c: ProofPageContent, words: _Words) -> str:
    named = len(c.company) <= _LONG_COMPANY
    head = words.theirs.format(_e(c.company)) if named else words.theirs_long
    urls = [d.source.url for d in c.done if d.source]
    repeated = {u for u in urls if urls.count(u) > 1}
    items = ""
    for n, d in enumerate(c.done):
        inner = _work(d, head, repeated, words)
        if n >= 2:  # these fold on a phone; the title is the summary
            inner = (
                f'<details class="fold wide"><summary><span>{_e(d.title)}'
                f"<small>One more piece of work</small></span></summary>{inner}</details>"
            )
        items += f'<li class="item">{inner}</li>'
    theirs = f'<h2 class="n2 c">{head}</h2>' if any(d.match for d in c.done) else ""
    once = "".join(_once(u, c) for u in dict.fromkeys(urls) if u in repeated)
    return (
        f'<section class="thread"><div class="heads" aria-hidden="true">{theirs}'
        f'<h2 class="n2 m">{words.mine}</h2></div><ol>{items}</ol>{once}</section>'
    )


def _record(c: ProofPageContent) -> str:
    r = c.record
    if r is None:
        return ""
    projects = "1 project" if len(r.items) == 1 else f"{len(r.items)} projects"
    rows = "".join(f"<div><dt>{_e(i.label)}</dt><dd>{_e(i.value)}</dd></div>" for i in r.items)
    counted = f", as counted on {_anchor(r.source.url)}" if r.source else ""
    return _band(
        "Public record",
        f'<details class="fold wide"><summary class="plain">{_e(r.unit)} in {projects}</summary>'
        f'<dl class="rec">{rows}</dl><p class="note">{_e(r.unit)}{counted}.</p></details>',
    )


def _roles(roles: tuple[OpenRole, ...]) -> str:
    """Roles with one address share it; otherwise each carries its own."""
    if len({r.url for r in roles}) == 1:
        return f"{_e(', '.join(r.title for r in roles))} {_anchor(roles[0].url, None, 'src')}"
    return "<br>".join(f"{_e(r.title)} {_anchor(r.url, None, 'src')}" for r in roles)


def _next(c: ProofPageContent, plan: _Plan) -> str:
    rows = [(_e(label), _e(text)) for label, text in plan.notes]
    if plan.ask:
        rows.insert(0, ("Reply", _e(plan.ask)))
    if c.open_roles:
        where = _e(c.company) if len(c.company) <= _LONG_COMPANY else "your company"
        rows.insert(0, (f"Open at {where}", _roles(c.open_roles)))
    if not rows:
        return ""
    wide = ' class="wide"' if len(rows) == 1 else ""
    inner = "".join(f"<div{wide}><dt>{label}</dt><dd>{x}</dd></div>" for label, x in rows)
    return _band("Next", f'<dl class="ask">{inner}</dl>')


def _elsewhere(c: ProofPageContent, plan: _Plan) -> str:
    def item(link: Link) -> str:
        detail = f"<small>{_e(link.detail)}</small>" if link.detail else ""
        return (
            f'<li><span class="lab">{_e(_label(link))}</span>'
            f"<span>{_anchor(link.url)}{detail}</span></li>"
        )

    main, rest = _split_links(c)
    inner = f'<ul class="links">{"".join(map(item, main))}</ul>' if main else ""
    if rest:
        names = ", ".join(
            dict.fromkeys(_shown(x.url) if _label(x) == "Link" else _label(x) for x in rest)
        )
        inner += (
            f'<details class="fold"><summary class="plain">{len(rest)} more: {_e(names)}</summary>'
            f'<ul class="links">{"".join(map(item, rest))}</ul></details>'
        )
    if plan.github:
        inner += f'<p class="note">{_e(plan.github)}.</p>'
    return _band("Elsewhere", inner) if inner else ""


_SUPPORT = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63})+")


def report_link(support_email: str, address: str) -> str:
    """The quiet "Report this page" link: a mailto to the support address with the page's own
    address in the body and nothing about the visitor. Empty when the setting is blank or is
    not one plain address (so a setting can never carry markup, a second recipient or a header)."""
    to = (support_email or "").strip()
    if not _SUPPORT.fullmatch(to) or len(to) > 254:
        return ""
    href = f"mailto:{to}?subject={quote('Report a page', safe='')}&body={quote(address, safe='')}"
    return f'<a class="report" href="{_e(href)}">Report this page</a>'


def render_page(
    content: ProofPageContent,
    *,
    support_email: str = "",
    address: str = "",
    track: Track = Track.ENGINEERING,
) -> str:
    plan = _plan(content)
    tech = "".join(f"<li>{_e(t)}</li>" for t in content.shared_tech)
    first = content.person.split(" ")[0] if content.person else "The author"
    body = (
        '<main class="page">'
        + _top(content, plan)
        + _noticed(content)
        + _thread(content, _WORDS[track])
        + (
            _band(
                "On both sides",
                f'<ul class="tech">{tech}</ul><p class="note">{_WORDS[track].shared}</p>',
            )
            if tech
            else ""
        )
        + _record(content)
        + _next(content, plan)
        + _elsewhere(content, plan)
        + f"<footer>Made with Outbound. {_e(first)} reviewed this page before sharing it."
        + report_link(support_email, address)
        + "</footer></main>"
    )
    return _document(f"{content.person}: written for {content.company}", body)
