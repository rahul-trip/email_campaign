"""One layout for every email the platform sends (message standard section 5).

A template says what happened (``EmailContent``); the layout turns it into a plain-text part and
an HTML part with the same words, so the text carries every fact and the one link in full. Links
come from the configured base URL, never from a request. No tracking: no pixel, no rewritten
links, no images, and the only anchor in the HTML is the one primary action.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from outbound.domain import theme_tokens as theme
from outbound.providers.ports import OutgoingEmail

SIGN_OFF = "The Outbound team"
MAX_SUBJECT = 50
MAX_STAFF_SUBJECT = 70

# The colours come from theme/theme.toml [email] (scripts/theme.py checks their contrast); an email
# client needs them inline, as plain hex.
_TEXT = theme.EMAIL_TEXT
_MUTED = theme.EMAIL_MUTED
_BRAND = theme.EMAIL_BRAND
_BUTTON = theme.EMAIL_BUTTON
_BUTTON_TEXT = theme.EMAIL_BUTTON_TEXT
_PAGE = theme.EMAIL_PAGE
_CARD = theme.EMAIL_CARD
_BORDER = theme.EMAIL_BORDER
_FONT = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


@dataclass(frozen=True)
class Action:
    """The one thing the reader can do: a verb label and a full URL."""

    label: str
    url: str


@dataclass(frozen=True)
class EmailContent:
    """What an email says. The first paragraph says what happened and why."""

    subject: str
    paragraphs: tuple[str, ...]
    why: str  # "You're getting this because ..." in plain words
    preheader: str = ""
    action: Action | None = None
    expiry: str = ""  # stated once, plainly
    security: str = ""  # the "didn't ask for this" line; empty on non-security mail


def fit_subject(subject: str, fallback: str, limit: int = MAX_SUBJECT) -> str:
    """The subject, or the shorter ``fallback`` when a long workspace name pushes it over."""
    return subject if len(subject) <= limit else fallback


def first_name(full_name: str) -> str:
    """The first word of a name (a name that is really an address counts as no name)."""
    word = full_name.strip().split(" ")[0] if full_name.strip() else ""
    return "" if "@" in word else word


def _valid_address(value: str) -> str:
    value = value.strip()
    return value if "@" in value and " " not in value else ""


# Who the platform's own emails come from when no legal name and address is configured.
DEFAULT_COMPANY_LINE = "Outbound Team · thehumanfriend.com"


class EmailLayout:
    def __init__(
        self, *, base_url: str, support_email: str = "", company_address: str = ""
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.support = _valid_address(support_email)
        self.company = " ".join(company_address.split())

    def url(self, path: str = "/") -> str:
        return f"{self.base_url}{path if path.startswith('/') else '/' + path}"

    def help_route(self, fallback: str) -> str:
        """Where to get help: the support address, or ``fallback`` when none is set."""
        return f"write to {self.support}" if self.support else fallback

    # ------------------------------------------------------------------ customers

    def customer(self, to: str, content: EmailContent, *, name: str = "") -> OutgoingEmail:
        greeting = f"Hi {first_name(name)}," if first_name(name) else "Hi,"
        footer = self._footer(content.why)
        return OutgoingEmail(
            to=to,
            subject=content.subject,
            text=self._text(greeting, content, footer, sign_off=True),
            html=self._html(greeting, content, footer, sign_off=True),
            reply_to=self.support,
        )

    def _footer(self, why: str) -> list[str]:
        lines = [f"Outbound · {self.company}" if self.company else DEFAULT_COMPANY_LINE, why]
        if self.support:
            lines.append(f"Help: {self.support}. You can also reply to this email.")
        return lines

    # ------------------------------------------------------------------ staff

    def staff(
        self, to: str, subject: str, paragraphs: tuple[str, ...], *, action: Action | None = None
    ) -> OutgoingEmail:
        """A terse alert: facts first, no greeting, no sign-off."""
        content = EmailContent(
            subject=subject,
            paragraphs=paragraphs,
            why="You're getting this because you are Outbound platform staff.",
            action=action,
        )
        footer = ["Outbound platform alert", content.why]
        return OutgoingEmail(
            to=to,
            subject=subject,
            text=self._text("", content, footer, sign_off=False),
            html=self._html("", content, footer, sign_off=False),
            reply_to="",
        )

    # ------------------------------------------------------------------ rendering

    def _text(
        self, greeting: str, content: EmailContent, footer: list[str], *, sign_off: bool
    ) -> str:
        blocks: list[str] = [greeting] if greeting else []
        blocks += list(content.paragraphs)
        if content.action:
            blocks.append(f"{content.action.label}:\n{content.action.url}")
        if content.expiry:
            blocks.append(content.expiry)
        if content.security:
            blocks.append(content.security)
        if sign_off:
            blocks.append(SIGN_OFF)
        blocks.append("-- \n" + "\n".join(footer))
        return "\n\n".join(blocks) + "\n"

    def _html(
        self, greeting: str, content: EmailContent, footer: list[str], *, sign_off: bool
    ) -> str:
        label = (
            f'<span style="font-size:13px;color:{_MUTED};padding-left:12px;">Staff alert</span>'
            if not sign_off
            else ""
        )
        header = (
            '<tr><td style="padding:20px 28px 12px 28px;'
            f"border-bottom:1px solid {_BORDER};"
            f'font-family:{_FONT};"><span class="wordmark" style="font-size:18px;'
            f'font-weight:700;color:{_BRAND};">Outbound</span>{label}</td></tr>'
        )

        def p(text: str, color: str = _TEXT, size: int = 16) -> str:
            return (
                f'<p style="margin:0 0 16px 0;font-size:{size}px;line-height:1.5;'
                f'color:{color};">{escape(text)}</p>'
            )

        body = [p(greeting)] if greeting else []
        body += [p(text) for text in content.paragraphs]
        if content.action:
            body.append(
                '<table role="presentation" cellpadding="0" cellspacing="0" border="0" '
                'style="margin:8px 0 20px 0;"><tr>'
                f'<td style="background:{_BUTTON};border-radius:6px;">'
                f'<a class="button" href="{escape(content.action.url, quote=True)}" '
                'style="display:inline-block;min-height:20px;padding:12px 24px;'
                f"font-family:{_FONT};font-size:16px;font-weight:600;line-height:20px;"
                f'color:{_BUTTON_TEXT};text-decoration:none;">'
                f"{escape(content.action.label)}</a></td></tr></table>"
            )
            body.append(
                p("Or paste this link into your browser:", _MUTED, 14)
                + f'<p style="margin:-8px 0 16px 0;font-size:14px;line-height:1.5;color:{_MUTED};'
                f'word-break:break-all;">{escape(content.action.url)}</p>'
            )
        if content.expiry:
            body.append(p(content.expiry))
        if content.security:
            body.append(p(content.security))
        if sign_off:
            body.append(p(SIGN_OFF))
        foot = "".join(p(line, _MUTED, 14) for line in footer)
        preheader = (
            f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;">'
            f"{escape(content.preheader)}</div>"
            if content.preheader
            else ""
        )
        return (
            '<!doctype html>\n<html lang="en" dir="ltr">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{escape(content.subject)}</title>\n</head>\n"
            f'<body style="margin:0;padding:0;background:{_PAGE};font-family:{_FONT};">\n'
            f"{preheader}\n"
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            f'style="background:{_PAGE};"><tr><td align="center" style="padding:24px 16px;">\n'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            f'style="max-width:600px;background:{_CARD};border-radius:8px;">' + header + "<tr>"
            '<td style="padding:32px 28px 16px 28px;">\n'
            + "\n".join(body)
            + '\n</td></tr><tr><td style="padding:8px 28px 28px 28px;'
            f'border-top:1px solid {_BORDER};">\n'
            + foot
            + "\n</td></tr></table>\n</td></tr></table>\n</body>\n</html>\n"
        )
