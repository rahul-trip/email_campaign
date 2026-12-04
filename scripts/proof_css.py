"""Make the stylesheet of the app's proof page preview from the public page's own style.

    uv run python -m scripts.proof_css

``web3/src/components/proof-page.css`` is ``outbound/api/proof_html.py::STYLE`` inside
``.proof-page``: the page's width rules answer to the preview's width, and dark follows the app's
theme. The few rules above it undo what the app's own base style adds.
``tests/api/test_proof_html_rich.py`` fails when the file is stale. ``scripts/theme.py`` runs this
too, when ``theme/theme.toml`` changes the page's colours.
"""

from __future__ import annotations

import re
from pathlib import Path

from outbound.api.proof_html import STYLE

TARGET = Path(__file__).resolve().parents[1] / "web3/src/components/proof-page.css"
WIDE = "(min-width:48rem)"


def build(style: str = STYLE) -> str:
    """The preview's stylesheet from the page's ``style`` (the page's own by default)."""
    faces = "\n".join(line for line in style.splitlines() if line.startswith("@font-face"))
    dark = re.search(r"@media \(prefers-color-scheme:dark\)\{:root\{(.*?)\}\}", style)
    assert dark, "the style has no dark colours"
    rules = style[: style.index("@media print")]
    rules = "\n".join(
        line
        for line in rules.splitlines()
        if not line.startswith(("@font-face", "html{", "@media (prefers-color-scheme"))
    )
    rules = rules.replace(":root{color-scheme:light dark;", "&{").replace("body{margin:0;", "&{")
    rules = rules.replace(f"@media {WIDE}", f"@container proof-page {WIDE}")
    colours = dark.group(1)
    return f"""/* Made by scripts/proof_css.py from outbound/api/proof_html.py. Do not edit. */
{faces}
.proof-page{{
container:proof-page/inline-size;
font-feature-settings:normal;
a{{text-decoration:underline}}
p{{max-width:none;text-wrap:wrap}}
*::before,*::after{{box-sizing:content-box}}
{rules}
}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]) .proof-page{{{colours}}}}}
:root[data-theme="dark"] .proof-page{{{colours}}}
"""


if __name__ == "__main__":
    TARGET.write_text(build())
    print(TARGET)
