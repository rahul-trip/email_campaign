"""theme/theme.toml is the one place a colour is written; scripts/theme.py writes it everywhere."""

from __future__ import annotations

from pathlib import Path

import pytest

from outbound.api import proof_html
from outbound.domain import theme_tokens
from outbound.services.email_layout import Action, EmailContent, EmailLayout
from scripts import theme


def changed(tmp_path: Path, old: str, new: str) -> theme.Theme:
    text = theme.SOURCE.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "theme.toml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return theme.load(path)


def test_every_output_matches_the_theme_file() -> None:
    assert theme.check(theme.load()) == [], "run `uv run python -m scripts.theme`"
    assert theme.main(["--check"]) == 0


def test_the_web_tokens_keep_both_dark_blocks_the_same() -> None:
    css = theme.web_css(theme.load())
    system = css.split(':root:not([data-theme="light"]) {')[1].split("}")[0]
    switch = css.split(':root[data-theme="dark"] {')[1].split("}")[0]
    assert system.split() == switch.split()
    assert "--primary-on-soft: var(--primary);" in css  # a reference stays a variable


def test_one_changed_value_reaches_every_output(tmp_path: Path) -> None:
    before = theme.load()
    after = changed(tmp_path, 'primary = "#4e1e61"', 'primary = "#5a1e70"')
    old, new = theme.outputs(before), theme.outputs(after)
    assert {path for path in old if old[path] != new[path]} == {
        theme.WEB_CSS,
        theme.TOKENS_PY,
        theme.MCP_APP,
        theme.FAVICON,
        theme.OFFLINE,
    }
    assert "#5a1e70" in new[theme.TOKENS_PY]  # the proof page's links and the emails' button
    assert "#5a1e70" in new[theme.FAVICON]
    assert "#5a1e70" in new[theme.OFFLINE]  # the offline page's button
    assert theme.icon_stamp(after) != theme.icon_stamp(before)  # so the PNGs are re-rendered
    assert theme.check(after)  # the files on disk are now stale


def test_the_proof_page_and_the_emails_take_their_colours_from_the_theme() -> None:
    assert theme_tokens.PROOF_LIGHT in proof_html.STYLE
    assert theme_tokens.PROOF_DARK in proof_html.STYLE
    mail = EmailLayout(base_url="https://app.example").customer(
        "a@example.com",
        EmailContent(
            subject="Hello", paragraphs=("Hi.",), why="Because.", action=Action("Open", "https://x")
        ),
    )
    for colour in (theme_tokens.EMAIL_BUTTON, theme_tokens.EMAIL_CARD, theme_tokens.EMAIL_BORDER):
        assert colour in (mail.html or "")


def test_a_reference_to_nothing_is_refused(tmp_path: Path) -> None:
    broken = changed(tmp_path, 'me = "{primary}"', 'me = "{nothing}"')
    with pytest.raises(theme.ThemeError, match="nothing"):
        theme.outputs(broken)


def test_a_pale_text_colour_and_a_non_hex_email_colour_are_refused(tmp_path: Path) -> None:
    pale = changed(tmp_path, 'them = "#0f766e"', 'them = "#9fd8d0"')
    assert any("them on bg" in p for p in theme.palette_problems(pale))
    soft = changed(tmp_path, 'brand = "{primary}"', 'brand = "{primary-soft}"')
    assert any("plain #rrggbb" in p for p in theme.palette_problems(soft))


def test_a_colour_written_outside_the_theme_is_found(tmp_path: Path) -> None:
    (tmp_path / "web4/src").mkdir(parents=True)
    (tmp_path / "outbound").mkdir()
    tsx = tmp_path / "web4/src/Thing.tsx"
    tsx.write_text('<div style={{ color: "#4f46e5" }} className="bg-white text-ink" />\n')
    py = tmp_path / "outbound/mail.py"
    py.write_text('BORDER = "1px solid rgb(229 231 235)"\nOK = "var(--teal)"  # see issue #12\n')
    html = tmp_path / "outbound/app.html"
    html.write_text(f"{theme.BEGIN}\n--bg: #ffffff;\n{theme.END}\nbody {{ background: white; }}\n")
    found = theme.stray_colours([tsx, py, html], root=tmp_path)
    assert found == [
        "web4/src/Thing.tsx:1  hex colour: #4f46e5",
        "web4/src/Thing.tsx:1  Tailwind colour: bg-white",
        "outbound/mail.py:1  colour function: rgb(2",
        "outbound/app.html:4  named colour: background: white",
    ]


def test_the_manifest_follows_the_theme_and_lists_stamped_icons() -> None:
    import json

    loaded = theme.load()
    data = json.loads(theme.MANIFEST.read_text(encoding="utf-8"))
    bg = loaded.roles("pwa", "light", ("theme", "background"))
    assert data["theme_color"] == bg["theme"] == loaded.light["bg"]
    assert data["background_color"] == bg["background"]
    assert data["display"] == "standalone" and data["start_url"] == "/"
    assert {i["purpose"] for i in data["icons"]} == {"any", "maskable"}
    for icon in data["icons"]:
        path = theme.ROOT / "web4/public" / icon["src"].lstrip("/")
        assert theme.png_stamp(path) == theme.icon_stamp(loaded), icon["src"]
