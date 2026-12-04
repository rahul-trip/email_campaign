"""The country footer: legal text built from the policy template and the sender's own details."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from outbound.domain.enums import Provenance, WorkspaceKind

_PLACEHOLDER = re.compile(r"\{(\w+)\}")

# Where we say the address came from, in words a recipient would recognise.
DATA_SOURCE = {
    Provenance.OPERATOR_GIVEN: "a personal introduction",
    Provenance.PUBLICLY_PUBLISHED: "your company's website",
    Provenance.API_DATABASE: "a professional business directory",
    Provenance.PATTERN_INFERRED: "your company's public email format",
    Provenance.REFERRAL: "a referral",
}

# Template placeholder -> the key in the workspace's sender profile.
_SENDER_KEYS = {
    "sender_legal_name": "legal_name",
    "postal_address": "postal_address",
    "registration_details": "registration_details",
    "contact_info": "contact_info",
}


# The line between an email and its trailer. The delimiter is "-- " (RFC 3676, with the trailing
# space) on its own line: mail clients fold what follows it, which is what a legal footer
# wants. Drafts saved before this layout use "--" without the space, so both are read.
FOOTER_MARK = "\n\n-- \n"
_FOOTER_SPLIT = re.compile(r"\n\n--[ ]?\n")


def split_footer(email: str) -> tuple[str, str, str]:
    """``(main, mark, footer)``: the email before its delimiter, the delimiter as written, and
    the footer after it. With no delimiter the mark and footer are empty."""
    found = _FOOTER_SPLIT.search(email)
    if found is None:
        return email, "", ""
    return email[: found.start()], found.group(0), email[found.end() :]


SIGN_OFF = "Best,"
OPT_OUT = "If this isn't relevant, reply 'no' and I won't email again."
# A person writing to an employer has no company name, legal entity or postal address to print.
JOB_SEEKER_OPT_OUT = OPT_OUT


def signature_block(sender: Mapping[str, Any], kind: WorkspaceKind = WorkspaceKind.SELLER) -> str:
    """The sign-off and at most four signature lines: name, title, company, and one contact line
    when the profile gives one. A job seeker signs with a name and a title, if they have one."""

    def value(key: str) -> str:
        return " ".join(str(sender.get(key) or "").split())

    lines = [value("signature_name")]
    title = value("signature_title")
    if title:
        lines.append(title)
    if kind is WorkspaceKind.SELLER:
        company = value("company_name")
        if company and company.lower() not in title.lower():
            lines.append(company)
        contact = value("contact_info")
        if contact:
            lines.append(contact)
    shown = [line for line in lines if line][:4]
    return "\n".join([SIGN_OFF, *shown])


def default_footer(sender: Mapping[str, Any], kind: WorkspaceKind = WorkspaceKind.SELLER) -> str:
    """The footer when the country has none of its own (country rules off, or skipped): a plain
    way out, then who is writing and where if the profile says, and the privacy page when it has
    one. Never fails: the legal name falls back to the company name and the postal address is
    optional (decision 49, 2026-12-03). A job seeker's is the way out, then who they are: name,
    city and LinkedIn profile, whichever the profile gives."""
    if kind is WorkspaceKind.JOB_SEEKER:
        return seeker_footer(sender)

    def value(key: str) -> str:
        return str(sender.get(key) or "").strip()

    who = value("legal_name") or value("company_name")
    where = value("postal_address")
    identity = ", ".join(part for part in (who, where) if part)
    privacy = value("privacy_url")
    if privacy:
        identity = f"{identity} \u00b7 Privacy: {privacy}" if identity else f"Privacy: {privacy}"
    return f"{OPT_OUT}\n{identity}" if identity else OPT_OUT


_LINKEDIN = re.compile(r"(?:https?://)?(?:[\w-]+\.)?linkedin\.com/(?:in|pub)/[^\s,;<>\"')]+", re.I)


def linkedin_url(sender: Mapping[str, Any]) -> str:
    """The person's LinkedIn profile address, when the profile's contact line holds one."""
    found = _LINKEDIN.search(str(sender.get("contact_info") or ""))
    return found.group(0).rstrip(".") if found else ""


def seeker_footer(sender: Mapping[str, Any]) -> str:
    """The opt-out line, then ``name \u00b7 city \u00b7 LinkedIn`` from the profile. A missing part
    is left out, never invented."""

    def value(key: str) -> str:
        return " ".join(str(sender.get(key) or "").split())

    name = value("signature_name")
    if name.startswith("["):
        name = ""
    who = " \u00b7 ".join(p for p in (name, value("location"), linkedin_url(sender)) if p)
    return f"{JOB_SEEKER_OPT_OUT}\n{who}" if who else JOB_SEEKER_OPT_OUT


def with_privacy(footer: str, sender: Mapping[str, Any]) -> str:
    """A seller's footer plus ``Privacy: <link>`` when the profile has a privacy page and the
    footer does not show it yet."""
    privacy = str(sender.get("privacy_url") or "").strip()
    if not privacy or privacy in footer:
        return footer
    return f"{footer}\nPrivacy: {privacy}"


class MissingProfileField(ValueError):
    def __init__(self, fields: list[str]) -> None:
        super().__init__(f"the sender profile needs: {', '.join(fields)}")
        self.fields = fields


def render_footer(template: str, sender: Mapping[str, Any], provenance: Provenance | None) -> str:
    """Fill ``template``. A blank sender field is an error: a footer with a hole is not legal."""
    missing: list[str] = []
    values: dict[str, str] = {}
    for name in dict.fromkeys(_PLACEHOLDER.findall(template)):
        if name == "data_source":
            values[name] = DATA_SOURCE.get(provenance or Provenance.API_DATABASE, "a public source")
            continue
        key = _SENDER_KEYS.get(name, name)
        value = str(sender.get(key) or "").strip()
        if not value:
            missing.append(key)
        values[name] = value
    if missing:
        raise MissingProfileField(missing)
    return _PLACEHOLDER.sub(lambda m: values[m.group(1)], template)
