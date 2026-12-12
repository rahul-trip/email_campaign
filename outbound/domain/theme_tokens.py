"""Made by scripts/theme.py from theme/theme.toml. Do not edit: change theme/theme.toml and run
``uv run python -m scripts.theme``.
"""

# ruff: noqa: E501  (one CSS declaration list per line, as the stylesheet takes it)
from typing import Final

# The public proof page (outbound/api/proof_html.py), as CSS declarations.
PROOF_LIGHT: Final = "--bg:#f7f4ee;--ink:#1b1915;--ink-2:#3a362f;--muted:#5c564c;--line:#ddd5c6;--me:#4e1e61;--them:#0f766e;--chip:#efeae0;"
PROOF_DARK: Final = "--bg:#13110e;--ink:#edebe7;--ink-2:#d0cdca;--muted:#a8a6a1;--line:rgb(255 250 240 / 0.13);--me:#ab74c4;--them:#5eead4;--chip:#2a2825;"
PROOF_PRINT: Final = "--bg:#ffffff;--ink:#000000;--ink-2:#222222;--muted:#444444;--line:#999999;--me:#4e1e61;--them:#0b5c56;--chip:#eeeeee;"

# The job search report PDF (outbound/services/seeker_report.py), as CSS declarations.
REPORT: Final = "--bg:#f7f4ee;--card:#fbf9f4;--ink:#1b1915;--muted:#5c564c;--line:#ddd5c6;--soft:rgb(78 30 97 / 0.08);--accent:#4e1e61;--accent-deep:#421653;--accent-ink:#fbf9f4;--good:#047857;--good-soft:#ecfdf5;--warn:#a16207;--warn-soft:#fffbeb;--bad:#be123c;--bad-soft:#fff1f2;"

# Outbound's own emails (outbound/services/email_layout.py): light only, plain hex.
EMAIL_PAGE: Final = "#f1ede4"
EMAIL_CARD: Final = "#fbf9f4"
EMAIL_TEXT: Final = "#1b1915"
EMAIL_MUTED: Final = "#5c564c"
EMAIL_BORDER: Final = "#ddd5c6"
EMAIL_BRAND: Final = "#4e1e61"
EMAIL_BUTTON: Final = "#4e1e61"
EMAIL_BUTTON_TEXT: Final = "#fbf9f4"
