"""Turning whatever an operator typed into a registrable root domain.

Uses the public-suffix snapshot bundled with ``tldextract`` and never fetches the list, so
results are deterministic and tests stay offline.
"""

from __future__ import annotations

import re

import tldextract

# India's regulator-only endings for banks and finance firms, newer than the bundled snapshot:
# without them every "<bank>.bank.in" reduces to "bank.in" and the banks become one company.
_EXTRACT = tldextract.TLDExtract(
    suffix_list_urls=(), cache_dir=None, extra_suffixes=("bank.in", "fin.in")
)

# Addresses and sites that are never a target company.
FREE_MAIL_DOMAINS = frozenset(
    {
        "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com",
        "yahoo.com", "ymail.com", "icloud.com", "me.com", "aol.com", "proton.me",
        "protonmail.com", "gmx.com", "gmx.de", "web.de", "mail.com", "zoho.com", "yandex.com",
    }
)  # fmt: skip
PLATFORM_DOMAINS = frozenset(
    {
        "linkedin.com", "facebook.com", "twitter.com", "x.com", "instagram.com", "youtube.com",
        "github.com", "wikipedia.org", "crunchbase.com", "medium.com", "reddit.com",
        "glassdoor.com", "indeed.com", "bloomberg.com", "reuters.com", "forbes.com",
        "amazon.com", "google.com", "bing.com",
        # Directories, review sites and data brokers: they list companies, never are one.
        "clutch.co", "g2.com", "capterra.com", "softwareadvice.com", "trustpilot.com",
        "yelp.com", "goodfirms.co", "sortlist.com", "zoominfo.com", "dnb.com", "owler.com",
        "tracxn.com", "pitchbook.com", "cbinsights.com", "dealroom.co", "wellfound.com",
        "angel.co", "builtin.com", "europages.com", "kompass.com", "thomasnet.com",
        "yellowpages.com", "manta.com", "apollo.io", "rocketreach.co", "signalhire.com",
        "leadiq.com", "marketbeat.com", "researchgate.net", "tavily.com",
        # News and reference sites.
        "techcrunch.com", "ft.com", "wsj.com", "businessinsider.com", "cnbc.com",
        "theguardian.com", "bbc.com", "bbc.co.uk", "sifted.eu", "venturebeat.com",
        "wired.com", "forbes.co.uk", "inc.com", "fastcompany.com", "gartner.com",
        "statista.com", "quora.com", "substack.com", "wordpress.com", "blogspot.com",
    }
)  # fmt: skip

_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*://", re.IGNORECASE)


# Two-letter endings that companies anywhere use, so they say nothing about a country.
_WORLDWIDE_ENDINGS = frozenset({"ai", "co", "fm", "gg", "io", "ly", "me", "sh", "so", "to", "tv"})


def is_country_site(domain: str) -> bool:
    """Whether a website's address ends in a country's code (".ca", ".de", ".co.uk")."""
    ending = domain.lower().rsplit(".", 1)[-1]
    return len(ending) == 2 and ending not in _WORLDWIDE_ENDINGS


def registrable_domain(value: str) -> str | None:
    """``https://uk.Example.co.uk/about?x=1`` becomes ``example.co.uk``; junk becomes None.

    Accepts a URL, a bare host, or an email address.
    """
    text = value.strip().lower()
    if not text:
        return None
    if "@" in text and not _SCHEME.match(text):
        text = text.rsplit("@", 1)[1]
    text = _SCHEME.sub("", text)
    host = re.split(r"[/?#]", text, maxsplit=1)[0].split(":")[0]
    parts = _EXTRACT(host)
    if not parts.domain or not parts.suffix:
        return None
    return f"{parts.domain}.{parts.suffix}"


# Names reserved for documentation and tests (RFC 2606 and 6761), and labels no company uses
# for its real website: a placeholder typed or found by mistake is never a target.
RESERVED_SUFFIXES = frozenset({"example", "invalid", "test", "localhost"})
RESERVED_DOMAINS = frozenset({"example.com", "example.org", "example.net", "example.edu"})
RESERVED_LABELS = frozenset({"test", "example"})


def is_reserved(domain: str) -> bool:
    """A placeholder address (example.com, anything under .example, .invalid, .test or
    .localhost, or a site whose name is just "test" or "example"), not a company's website."""
    domain = domain.strip().lower()
    if domain in RESERVED_DOMAINS:
        return True
    parts = _EXTRACT(domain)
    last = domain.rsplit(".", 1)[-1]
    return last in RESERVED_SUFFIXES or parts.domain in RESERVED_LABELS


def is_free_mail(domain: str) -> bool:
    return domain in FREE_MAIL_DOMAINS


def is_platform(domain: str) -> bool:
    return domain in PLATFORM_DOMAINS
