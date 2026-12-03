"""The public proof-of-work page, as plain server-made HTML: no script, no image, no font
download, no form. One module holds the template and its style, so the page's content security
policy can name the style by hash and allow nothing else.

Everything printed is escaped. A link is printed only when it is an http(s) address, as an anchor
with ``rel="nofollow noopener noreferrer"``. Colours are the app's tokens (``web3/src/styles.css``)
in light and dark, chosen by ``prefers-color-scheme``; the type is the system font stack. The
design is one column of about 70 characters a line, 16px text, and works at phone width.
"""

# ruff: noqa: E501  (the stylesheet is hashed into the CSP, so it stays as written, line by line)
from __future__ import annotations

import base64
import hashlib
from html import escape

from outbound.domain.proof_page import Link, ProofPageContent, safe_url

STYLE = """\
:root{color-scheme:light dark;--bg:#faf9f7;--surface:#ffffff;--surface-2:#f7f6fb;--line:rgb(24 24 27 / .14);--ink:#18181b;--ink-2:#3f3f46;--muted:#5b5b66;--faint:#5b5b66;--primary:#4f46e5;--primary-ink:#ffffff}
@media (prefers-color-scheme:dark){:root{--bg:#0f1117;--surface:#171a23;--surface-2:#1c202b;--line:rgb(255 255 255 / .13);--ink:#e9ebf0;--ink-2:#c9ccd6;--muted:#a0a6b4;--faint:#a0a6b4;--primary:#818cf8;--primary-ink:#0f1117}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;overflow-wrap:anywhere}
main{max-width:38rem;margin:0 auto;padding:3rem 1rem 2rem}
.for{display:flex;align-items:center;gap:.5rem;margin:0 0 .75rem;color:var(--primary);font-size:.8125rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase}
.for::before{content:"";width:.5rem;height:.5rem;border-radius:50%;background:var(--primary);flex:none}
h1{margin:0;font-size:2.25rem;line-height:1.15;font-weight:700;letter-spacing:-.01em}
.headline{margin:.5rem 0 0;color:var(--muted);font-size:1.0625rem}
h2{margin:0 0 .75rem;color:var(--muted);font-size:.8125rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase}
section{margin:2.25rem 0 0}
.card{background:var(--surface);border:1px solid var(--line);border-radius:.875rem;padding:1.25rem}
.card p{margin:0;max-width:62ch;font-size:1.0625rem}
.item{background:var(--surface-2);border:1px solid var(--line);border-radius:.875rem;padding:1.125rem 1.25rem;margin:0 0 .75rem}
.item h3{margin:0;font-size:1.0625rem;line-height:1.35;font-weight:600}
.item p{margin:.375rem 0 0;max-width:62ch;color:var(--ink-2)}
a{color:var(--primary);text-underline-offset:.2em}
a:focus-visible{outline:2px solid var(--primary);outline-offset:2px;border-radius:.25rem}
.src{display:inline-block;margin-top:.5rem;font-size:.9375rem}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:.5rem;list-style:none;margin:0;padding:0}
.facts li{background:var(--surface);border:1px solid var(--line);border-radius:.625rem;padding:.625rem .875rem;font-size:.9375rem;color:var(--ink-2)}
.links{display:flex;flex-wrap:wrap;gap:.625rem}
.links a{display:inline-block;padding:.5rem 1rem;border:1px solid var(--line);border-radius:.625rem;background:var(--surface);color:var(--ink);font-weight:600;text-decoration:none}
.links a:first-child{background:var(--primary);border-color:var(--primary);color:var(--primary-ink)}
footer{margin:3rem 0 0;color:var(--faint);font-size:.8125rem}
.none{padding-top:6rem;text-align:center;color:var(--muted)}
"""

STYLE_HASH = "sha256-" + base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()

CSP = (
    f"default-src 'none'; style-src '{STYLE_HASH}'; img-src 'none'; frame-ancestors 'none'; "
    "base-uri 'none'; form-action 'none'"
)

HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
}

_REL = 'rel="nofollow noopener noreferrer"'


def _e(value: str) -> str:
    return escape(value, quote=True)


def _shown(url: str) -> str:
    """An address as it reads on the page: no scheme, no trailing slash."""
    return url.split("://", 1)[-1].rstrip("/")


def _anchor(link: Link, text: str | None = None, css: str = "") -> str:
    url = safe_url(link.url)
    if url is None:  # never print a link that is not http(s)
        return _e(text or link.label)
    klass = f' class="{css}"' if css else ""
    return f'<a{klass} href="{_e(url)}" {_REL}>{_e(text or link.label)}</a>'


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
        '<main class="none"><h1>This page is not available</h1>'
        "<p>The address may be wrong, or the page may have been taken down.</p></main>",
    )


def render_page(content: ProofPageContent) -> str:
    first = content.person.split(" ")[0] if content.person else "The author"
    done = "".join(
        '<div class="item"><h3>'
        + _e(d.title)
        + "</h3><p>"
        + _e(d.text)
        + "</p>"
        + (_anchor(d.source, _shown(d.source.url), "src") if d.source else "")
        + "</div>"
        for d in content.done
    )
    facts = "".join(f"<li>{_e(f.text)}</li>" for f in content.shown_facts)
    inline = {d.source.url for d in content.done if d.source}  # already shown with their item
    links = "".join(_anchor(link) for link in content.links if link.url not in inline)
    body = (
        "<main>"
        f'<p class="for">Written for {_e(content.company)}</p>'
        f"<h1>{_e(content.person)}</h1>"
        + (f'<p class="headline">{_e(content.headline)}</p>' if content.headline else "")
        + f'<section><h2>What I noticed</h2><div class="card"><p>{_e(content.noticed)}</p></div>'
        "</section>"
        f"<section><h2>Where I have done this</h2>{done}</section>"
        + (f'<section><ul class="facts">{facts}</ul></section>' if facts else "")
        + (f'<section><div class="links">{links}</div></section>' if links else "")
        + f"<footer>Made with Outbound. {_e(first)} reviewed this page before sharing it."
        "</footer></main>"
    )
    return _document(f"{content.person}: written for {content.company}", body)
