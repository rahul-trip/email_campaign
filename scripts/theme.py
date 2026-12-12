"""Write every colour in the product from the one theme file, ``theme/theme.toml``.

    uv run python -m scripts.theme           # rewrite the outputs (and re-render the PNG icons)
    uv run python -m scripts.theme --check   # fail when an output is stale or a colour is stray

The outputs are the web app's tokens (``web4/src/theme.generated.css``), the public proof page's
and Outbound's own emails' colours (``outbound/domain/theme_tokens.py``, which
``outbound/api/proof_html.py`` and ``outbound/services/email_layout.py`` read), the chat app card's
fallback colours (a marked block in ``outbound/api/mcp/app.html``), the installed app's offline
page's stylesheet (a marked block in ``web4/public/offline.css``) and the favicon
(``web4/public/favicon.svg``, and its PNGs, rendered by ``web4/scripts/render-icons.mjs``).

``--check`` also fails when a colour is written anywhere else in ``outbound/``, ``scripts/`` or the
web app, and when a proof page or email text colour is under AA contrast. The web app's own
palette rules (contrast, an accent never taken for a status) are ``npm run check:tokens``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "theme/theme.toml"
WEB_CSS = ROOT / "web4/src/theme.generated.css"
TOKENS_PY = ROOT / "outbound/domain/theme_tokens.py"
MCP_APP = ROOT / "outbound/api/mcp/app.html"
FAVICON = ROOT / "web4/public/favicon.svg"
MANIFEST = ROOT / "web4/public/manifest.webmanifest"
OFFLINE = ROOT / "web4/public/offline.css"
PNGS = tuple(
    ROOT / "web4/public" / name
    for name in (
        "favicon-32.png",
        "apple-touch-icon.png",
        "icon-192.png",
        "icon-512.png",
        "icon-maskable-512.png",
    )
)
GENERATED = (WEB_CSS, TOKENS_PY, FAVICON, MANIFEST)

MADE = "Made by scripts/theme.py from theme/theme.toml. Do not edit"
BEGIN = "/* theme: made by scripts/theme.py from theme/theme.toml; do not edit */"
END = "/* theme: end */"

_REF = re.compile(r"\{([\w-]+)\}")
AA_TEXT = 4.5

# The chat app's own variable each fallback stands behind (MCP Apps host styles). The card keeps
# the chat app's surfaces and text, and carries Outbound only in its accent: a role mapped to None
# is ours in every chat app (decision 118).
MCP_HOST: dict[str, str | None] = {
    "bg": "--color-background-primary",
    "bg2": "--color-background-secondary",
    "text": "--color-text-primary",
    "muted": "--color-text-secondary",
    "line": "--color-border-primary",
    "good": "--color-text-success",
    "warn": "--color-text-warning",
    "bad": "--color-text-danger",
    "accent": None,
    "accent-ink": None,
    "accent-soft": None,
    "teal": None,
}
EMAIL_ROLES = ("page", "card", "text", "muted", "border", "brand", "button", "button-text")
REPORT_ROLES = (
    "bg",
    "card",
    "ink",
    "muted",
    "line",
    "soft",
    "accent",
    "accent-deep",
    "accent-ink",
    "good",
    "good-soft",
    "warn",
    "warn-soft",
    "bad",
    "bad-soft",
)
PROOF_ROLES = ("bg", "ink", "ink-2", "muted", "line", "me", "them", "chip")
OFFLINE_ROLES = (
    "bg",
    "ink",
    "ink-2",
    "muted",
    "icon-bg",
    "primary",
    "primary-hover",
    "primary-ink",
    "loop",
    "arrow",
)


class ThemeError(ValueError):
    """The theme file is not usable: a missing role, a reference to nothing, a contrast too low."""


@dataclass(frozen=True)
class Theme:
    light: dict[str, str]
    dark: dict[str, str]  # only what differs from light
    sections: dict[str, Any]

    def mode(self, name: str) -> dict[str, str]:
        return self.light if name == "light" else {**self.light, **self.dark}

    def value(self, mode: str, text: str) -> str:
        """``text`` with every ``{token}`` replaced by that token's value in ``mode``."""
        tokens = self.mode(mode)

        def resolve(text: str, seen: tuple[str, ...]) -> str:
            def one(match: re.Match[str]) -> str:
                name = match.group(1)
                if name in seen:
                    raise ThemeError(f"{{{name}}} refers to itself through {' -> '.join(seen)}")
                if name not in tokens:
                    raise ThemeError(f"{{{name}}} is not a token of [{mode}]")
                return resolve(tokens[name], (*seen, name))

            return _REF.sub(one, text)

        return resolve(text, ())

    def roles(self, section: str, mode: str, required: tuple[str, ...]) -> dict[str, str]:
        """A section's roles in ``mode``: its shared values, then ``[section.mode]`` over them."""
        table = self.sections.get(section, {})
        shared = {k: v for k, v in table.items() if isinstance(v, str)}
        own = table.get(mode, {})
        merged = {**shared, **own} if mode != "print" else dict(own)
        missing = [r for r in required if r not in merged]
        if missing:
            raise ThemeError(f"[{section}] has no {', '.join(missing)} for {mode}")
        base = "light" if mode == "print" else mode
        return {r: self.value(base, merged[r]) for r in required}


def load(path: Path = SOURCE) -> Theme:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    light, dark = data.pop("light"), data.pop("dark")
    stray = sorted(set(dark) - set(light))
    if stray:
        raise ThemeError(f"[dark] sets {', '.join(stray)}, which [light] does not have")
    return Theme(light=light, dark=dark, sections=data)


# ------------------------------------------------------------------ colour arithmetic


def rgba(value: str) -> tuple[float, float, float, float]:
    """``#rgb``, ``#rrggbb`` or ``rgb(r g b / a)`` as 0..1 channels."""
    m = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value)
    if m:
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
        return r, g, b, 1.0
    m = re.fullmatch(r"rgb\(\s*(\d+)\s+(\d+)\s+(\d+)\s*(?:/\s*([\d.]+)\s*)?\)", value)
    if m:
        r, g, b = (int(m.group(i)) / 255 for i in (1, 2, 3))
        return r, g, b, float(m.group(4) or 1)
    raise ThemeError(f'cannot read the colour "{value}"')


def contrast(fg: str, bg: str) -> float:
    def lum(c: tuple[float, float, float, float]) -> float:
        lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c[:3]]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    hi, lo = sorted((lum(rgba(fg)), lum(rgba(bg))), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def palette_problems(theme: Theme) -> list[str]:
    """The proof page's and the emails' text colours against AA (4.5:1, never rounded)."""
    found = []
    for mode in ("light", "dark"):
        proof = theme.roles("proof", mode, PROOF_ROLES)
        for role in ("ink", "ink-2", "muted", "me", "them"):
            ratio = contrast(proof[role], proof["bg"])
            if ratio < AA_TEXT:
                found.append(f"proof page {mode}: {role} on bg is {ratio:.2f}:1, under 4.5:1")
    email = theme.roles("email", "light", EMAIL_ROLES)
    for fg, bg in (("text", "card"), ("muted", "card"), ("brand", "card")):
        ratio = contrast(email[fg], email[bg])
        if ratio < AA_TEXT:
            found.append(f"email: {fg} on {bg} is {ratio:.2f}:1, under 4.5:1")
    ratio = contrast(email["button-text"], email["button"])
    if ratio < AA_TEXT:
        found.append(f"email: button-text on button is {ratio:.2f}:1, under 4.5:1")
    found += [
        f"[email] {role} is {value}: an email needs a plain #rrggbb"
        for role, value in email.items()
        if not re.fullmatch(r"#[0-9a-f]{6}", value)
    ]
    return found


# ------------------------------------------------------------------ the outputs


def _css_value(value: str) -> str:
    return _REF.sub(r"var(--\1)", value)


def _declarations(tokens: dict[str, str], indent: str) -> str:
    return "".join(f"{indent}--{name}: {_css_value(value)};\n" for name, value in tokens.items())


def web_css(theme: Theme) -> str:
    dark = theme.dark
    return (
        f"/* {MADE}: change theme/theme.toml and run `uv run python -m scripts.theme`.\n"
        "   src/styles.css maps these to Tailwind utilities (@theme). */\n\n"
        ":root {\n  color-scheme: light;\n"
        + _declarations(theme.light, "  ")
        + "}\n\n@media (prefers-color-scheme: dark) {\n"
        '  /* The same values as :root[data-theme="dark"] below. */\n'
        '  :root:not([data-theme="light"]) {\n    color-scheme: dark;\n'
        + _declarations(dark, "    ")
        + '  }\n}\n\n:root[data-theme="dark"] {\n  color-scheme: dark;\n'
        + _declarations(dark, "  ")
        + "}\n"
    )


def _proof(theme: Theme, mode: str) -> str:
    return "".join(f"--{k}:{v};" for k, v in theme.roles("proof", mode, PROOF_ROLES).items())


def tokens_py(theme: Theme) -> str:
    email = theme.roles("email", "light", EMAIL_ROLES)
    lines = [
        f'"""{MADE}: change theme/theme.toml and run',
        "``uv run python -m scripts.theme``.",
        '"""',
        "",
        "# ruff: noqa: E501  (one CSS declaration list per line, as the stylesheet takes it)",
        "from typing import Final",
        "",
        "# The public proof page (outbound/api/proof_html.py), as CSS declarations.",
        f'PROOF_LIGHT: Final = "{_proof(theme, "light")}"',
        f'PROOF_DARK: Final = "{_proof(theme, "dark")}"',
        f'PROOF_PRINT: Final = "{_proof(theme, "print")}"',
        "",
        "# The job search report PDF (outbound/services/seeker_report.py), as CSS declarations.",
        'REPORT: Final = "'
        + "".join(f"--{k}:{v};" for k, v in theme.roles("report", "light", REPORT_ROLES).items())
        + '"',
        "",
        "# Outbound's own emails (outbound/services/email_layout.py): light only, plain hex.",
        *(f'EMAIL_{role.upper().replace("-", "_")}: Final = "{email[role]}"' for role in email),
        "",
    ]
    return "\n".join(lines)


def mcp_app(theme: Theme, current: str) -> str:
    light = theme.roles("mcp_app", "light", tuple(MCP_HOST))
    dark = theme.roles("mcp_app", "dark", tuple(MCP_HOST))
    block = "".join(
        f"  --{role}: var({host}, light-dark({light[role]}, {dark[role]}));\n"
        if host
        else f"  --{role}: light-dark({light[role]}, {dark[role]});\n"
        for role, host in MCP_HOST.items()
    )
    return _marked(MCP_APP, current, block)


def _marked(path: Path, current: str, block: str) -> str:
    """``current`` with the text between its theme marks replaced by ``block``."""
    start, end = current.find(BEGIN), current.find(END)
    if start < 0 or end < start:
        raise ThemeError(f"{path.relative_to(ROOT)} has lost its theme marks")
    indent = current[current.rfind("\n", 0, end) + 1 : end]
    return f"{current[: start + len(BEGIN)]}\n{block}{indent}{current[end:]}"


def offline_page(theme: Theme, current: str) -> str:
    """The offline page's colours: light on :root, dark under the system's dark setting."""
    light = theme.roles("offline", "light", OFFLINE_ROLES)
    dark = theme.roles("offline", "dark", OFFLINE_ROLES)
    block = (
        ":root {\n"
        + "".join(f"  --{role}: {value};\n" for role, value in light.items())
        + "}\n@media (prefers-color-scheme: dark) {\n  :root {\n"
        + "".join(f"    --{role}: {value};\n" for role, value in dark.items())
        + "  }\n}\n"
    )
    return _marked(OFFLINE, current, block)


def favicon(theme: Theme) -> str:
    light = theme.roles("favicon", "light", ("loop", "arrow"))
    dark = theme.roles("favicon", "dark", ("loop", "arrow"))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 88 88" fill="none">\n'
        f"  <!-- {MADE}. -->\n"
        "  <style>\n"
        f"    .a {{ stroke: {light['loop']} }}\n"
        f"    .b {{ stroke: {light['arrow']} }}\n"
        f"    @media (prefers-color-scheme: dark) {{ .a {{ stroke: {dark['loop']} }} "
        f".b {{ stroke: {dark['arrow']} }} }}\n"
        "  </style>\n"
        '  <path class="a" d="M42 74C25 74 14 62 14 46C14 30 25 18 42 18" stroke-width="9" '
        'stroke-linecap="round"/>\n'
        '  <path class="b" d="M36 52L68 20" stroke-width="9" stroke-linecap="round" '
        'stroke-linejoin="round"/>\n'
        '  <path class="b" d="M48 20H68V40" stroke-width="9" stroke-linecap="round" '
        'stroke-linejoin="round"/>\n'
        "</svg>\n"
    )


def icon_stamp(theme: Theme) -> str:
    """What the PNG icons were rendered from: the favicon and the home-screen tile's colour."""
    tile = theme.roles("favicon", "light", ("tile",))["tile"]
    return hashlib.sha256(f"{favicon(theme)}\n{tile}".encode()).hexdigest()[:16]


def png_stamp(path: Path) -> str:
    """The ``theme`` text chunk of a PNG (written by web4/scripts/render-icons.mjs), or ""."""
    data = path.read_bytes() if path.exists() else b""
    at = 8
    while at + 8 <= len(data):
        (size,), kind = struct.unpack(">I", data[at : at + 4]), data[at + 4 : at + 8]
        body = data[at + 8 : at + 8 + size]
        if kind == b"tEXt" and body.startswith(b"theme\0"):
            return body[6:].decode()
        at += 12 + size
    return ""


def manifest(theme: Theme) -> str:
    """The installed app's manifest: the name, how it opens, its colours and icons."""
    pwa = theme.roles("pwa", "light", ("theme", "background"))
    icons = [
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {
            "src": "/icon-maskable-512.png",
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "maskable",
        },
    ]
    data = {
        "id": "/",
        "name": "Outbound",
        "short_name": "Outbound",
        "description": "Find companies that fit, and write personal emails a person approves.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "theme_color": pwa["theme"],
        "background_color": pwa["background"],
        "icons": icons,
    }
    return json.dumps(data, indent=2) + "\n"


def outputs(theme: Theme) -> dict[Path, str]:
    """Every text output as it should be."""
    return {
        WEB_CSS: web_css(theme),
        TOKENS_PY: tokens_py(theme),
        MCP_APP: mcp_app(theme, MCP_APP.read_text(encoding="utf-8")),
        FAVICON: favicon(theme),
        MANIFEST: manifest(theme),
        OFFLINE: offline_page(theme, OFFLINE.read_text(encoding="utf-8")),
    }


# ------------------------------------------------------------------ stray colours

SCANNED = ("outbound", "scripts", "web4/src", "web4/public", "web4/index.html")
TEXT = (".py", ".html", ".css", ".svg", ".ts", ".tsx", ".js", ".mjs")
# The generated API client (OpenAPI text, not styles), and this file (it names what it looks for).
SKIPPED = {"web4/src/api/schema.ts", "scripts/theme.py"}
# A deliberate exception: (path, the text found) and the reason.
ALLOWED: dict[tuple[str, str], str] = {}
NAMED = (
    "white|black|red|green|blue|yellow|orange|purple|pink|brown|gray|grey|silver|navy|teal|"
    "maroon|olive|lime|aqua|cyan|magenta|fuchsia|indigo|violet|gold|crimson|coral|salmon|tomato"
)
STRAY = (
    (re.compile(r"(?<![&\w/])#[0-9a-fA-F]{3,8}\b(?![-\w])"), "hex colour"),
    (re.compile(r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(\s*[\d.]"), "colour function"),
    (
        re.compile(
            r"\b(?:color|background(?:-color)?|backgroundColor|fill|stroke|outline(?:-color)?|"
            r"border(?:-[a-z]+)*(?:-color)?|box-shadow|boxShadow|text-shadow)\s*[:=]\s*"
            rf"[\"'{{]?[^;\"'}}\n]*?(?<![-\w])(?:{NAMED})\b(?![-\w])",
            re.IGNORECASE,
        ),
        "named colour",
    ),
    (
        re.compile(r"\b(?:bg|text|border|fill|stroke|ring|from|via|to)-(?:white|black)\b"),
        "Tailwind colour",
    ),
)


def scanned_files(root: Path = ROOT) -> list[Path]:
    listed = subprocess.run(
        # git from PATH, as a developer and CI run it
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", *SCANNED],  # noqa: S607
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return [root / f for f in listed if f.endswith(TEXT) and f not in SKIPPED]


def stray_colours(files: list[Path], root: Path = ROOT) -> list[str]:
    """Every colour written outside the theme and its outputs, as "path:line  what: text"."""
    generated = {root / p.relative_to(ROOT) for p in GENERATED}
    found = []
    for path in files:
        if path in generated or not path.exists():
            continue
        inside = False
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if BEGIN in line:
                inside = True
            if END in line:
                inside = False
                continue
            if inside:
                continue
            name = path.relative_to(root).as_posix()
            for pattern, what in STRAY:
                for hit in pattern.finditer(line):
                    if (name, hit.group(0).strip()) not in ALLOWED:
                        found.append(f"{name}:{n}  {what}: {hit.group(0).strip()}")
    return found


# ------------------------------------------------------------------ the command


def render_icons(theme: Theme) -> None:
    tile = theme.roles("favicon", "light", ("tile",))["tile"]
    web = ROOT / "web4"
    if not (web / "node_modules/@playwright/test").exists():
        raise ThemeError("the PNG icons need web4's Playwright: run `npm ci` in web4/, then again")
    subprocess.run(
        ["node", "scripts/render-icons.mjs", tile, icon_stamp(theme)],  # noqa: S607  (node from PATH)
        cwd=web,
        check=True,
    )


def check(theme: Theme) -> list[str]:
    problems = palette_problems(theme)
    for path, text in outputs(theme).items():
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            problems.append(f"{path.relative_to(ROOT)} is stale")
    stamp = icon_stamp(theme)
    problems += [f"{p.relative_to(ROOT)} is stale" for p in PNGS if png_stamp(p) != stamp]
    problems += stray_colours(scanned_files())
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="fail when anything is stale")
    args = parser.parse_args(argv)
    try:
        theme = load()
        if args.check:
            problems = check(theme)
            if problems:
                print(
                    "The theme is out of step (theme/theme.toml, docs/design.md):", file=sys.stderr
                )
                print("  " + "\n  ".join(problems), file=sys.stderr)
                print(
                    "Fix: run `uv run python -m scripts.theme`; write colours only in "
                    "theme/theme.toml.",
                    file=sys.stderr,
                )
                return 1
            print(
                "Theme: every output matches theme/theme.toml and no colour is written elsewhere."
            )
            return 0
        problems = palette_problems(theme)
        if problems:
            raise ThemeError("; ".join(problems))
        for path, text in outputs(theme).items():
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                path.write_text(text, encoding="utf-8")
                print(f"wrote {path.relative_to(ROOT)}")
        stamp = icon_stamp(theme)
        if any(png_stamp(p) != stamp for p in PNGS):
            render_icons(theme)
            print(f"wrote {', '.join(str(p.relative_to(ROOT)) for p in PNGS)}")
        return 0
    except ThemeError as error:
        print(f"theme/theme.toml: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
