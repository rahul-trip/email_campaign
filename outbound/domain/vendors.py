"""The third-party services the platform pays for, and how their settings are named (Phase 6d.4).

Pure data: which vendor owns which key, and how a key is shown (never in full)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Vendor:
    code: str
    name: str
    setting: str  # the ``Settings`` field that holds its key
    role: str  # what it does: llm, search, finder, verifier, resolver, registry
    note: str = ""  # what to know before adding a key; shown in the console


VENDORS: tuple[Vendor, ...] = (
    Vendor("llm", "Language model", "llm_api_key", "llm"),
    Vendor("tavily", "Tavily", "tavily_api_key", "search"),
    Vendor(
        "mojeek",
        "Mojeek",
        "mojeek_api_key",
        "search",
        "Backup web search, asked when Tavily fails or finds little. Use a Business plan key or "
        "higher: results are stored, and the Startup plan does not allow that.",
    ),
    Vendor("hunter", "Hunter", "hunter_api_key", "finder"),
    Vendor("zerobounce", "ZeroBounce", "zerobounce_api_key", "finder"),
    Vendor("anymailfinder", "Anymail Finder", "anymailfinder_api_key", "finder"),
    Vendor("prospeo", "Prospeo", "prospeo_api_key", "finder"),
    Vendor("icypeas", "Icypeas", "icypeas_api_key", "finder"),
    Vendor("generect", "Generect", "generect_api_key", "finder"),
    Vendor("orbisearch", "OrbiSearch", "orbisearch_api_key", "verifier"),
    Vendor("myemailverifier", "MyEmailVerifier", "myemailverifier_api_key", "verifier"),
    Vendor("millionverifier", "MillionVerifier", "millionverifier_api_key", "verifier"),
    Vendor("bounceban", "BounceBan", "bounceban_api_key", "resolver"),
    Vendor("scrubby", "Scrubby", "scrubby_api_key", "resolver"),
    Vendor("enrichley", "Enrichley", "enrichley_api_key", "resolver"),
    Vendor("companies_house", "Companies House", "companies_house_api_key", "registry"),
    Vendor("exa", "Exa", "exa_api_key", "discovery"),
)
BY_CODE: dict[str, Vendor] = {v.code: v for v in VENDORS}

# Services that cost nothing and have no key an admin manages here. Their names are on the cost
# ledger, but they are never the language model's: a call of theirs is not the model's refusal
# or spend. ("github" may carry an optional token from the environment, ``GITHUB_TOKEN``.)
FREE_SERVICES: tuple[str, ...] = (
    "github",
    "job_boards",
    "yc_directory",
    "techeu",
    "hn_hiring",
    "hiring_boards",
    "directory",
    "gleif",
)

# How many keys one "Add keys" request may carry. A vendor may have any number of live keys
# (one key in use until it fails, ``providers/keypool.py``); this only bounds one request.
MAX_KEYS_PER_ADD = 500

# The language-model settings an admin may change without a deploy, and their types.
LLM_FIELDS: dict[str, type] = {
    "llm_provider": str,
    "llm_model": str,
    "llm_base_url": str,
    "llm_copy_model": str,
    "llm_extract_model": str,
    "llm_temperature": float,
    "llm_max_tokens": int,
}

RETIRED_KEPT_DAYS = 30


def mask(last4: str) -> str:
    """How a key is shown anywhere but the explicit reveal."""
    return f"••••{last4}" if last4 else "not set"


def is_model_provider(name: str) -> bool:
    """A ledger provider name that is the language model's (its provider preset), so whatever no
    vendor and no free service claims. The same rule as ``VendorService._spend``."""
    return name not in BY_CODE and name not in FREE_SERVICES
