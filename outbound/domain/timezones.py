"""A job seeker's own timezone, proposed from where they live. Only shown and filled in: it never
affects a search, a ranking or a model prompt. No I/O: whether a name is a real IANA zone is
checked by the service that saves it."""

from __future__ import annotations

import re

MAX_ZONE_LENGTH = 64
_IST = "Asia/Kolkata"
_CET = "Europe/Berlin"

# Lower-case place words (a city or a country) and their IANA zone.
ZONE_OF: dict[str, str] = {
    **dict.fromkeys(
        ("india", "delhi ncr", "ncr", "new delhi", "delhi", "gurugram", "gurgaon", "noida",
         "bengaluru", "bangalore", "mumbai", "navi mumbai", "thane", "hyderabad", "pune",
         "chennai", "kolkata", "ahmedabad", "jaipur", "kochi", "indore", "coimbatore",
         "lucknow", "chandigarh"),
        _IST,
    ),
    "san francisco": "America/Los_Angeles", "los angeles": "America/Los_Angeles",
    "seattle": "America/Los_Angeles", "san jose": "America/Los_Angeles",
    "palo alto": "America/Los_Angeles", "denver": "America/Denver",
    "chicago": "America/Chicago", "austin": "America/Chicago",
    "new york": "America/New_York", "boston": "America/New_York",
    "atlanta": "America/New_York", "washington": "America/New_York",
    "toronto": "America/Toronto", "vancouver": "America/Vancouver",
    "london": "Europe/London", "united kingdom": "Europe/London", "uk": "Europe/London",
    "dublin": "Europe/Dublin", "ireland": "Europe/Dublin",
    "lisbon": "Europe/Lisbon", "portugal": "Europe/Lisbon",
    **dict.fromkeys(("berlin", "munich", "germany", "amsterdam", "netherlands", "paris",
                     "france", "madrid", "barcelona", "spain", "stockholm", "sweden",
                     "warsaw", "poland", "zurich", "switzerland"), _CET),
    "dubai": "Asia/Dubai", "singapore": "Asia/Singapore", "tokyo": "Asia/Tokyo",
    "sydney": "Australia/Sydney", "melbourne": "Australia/Melbourne",
    "sao paulo": "America/Sao_Paulo", "lagos": "Africa/Lagos", "nairobi": "Africa/Nairobi",
    "cairo": "Africa/Cairo", "karachi": "Asia/Karachi", "dhaka": "Asia/Dhaka",
    "manila": "Asia/Manila", "hong kong": "Asia/Hong_Kong",
}  # fmt: skip

# A short list for the field to offer beside the detected zone.
COMMON_ZONES = (
    "Asia/Kolkata", "Europe/London", "Europe/Berlin", "Europe/Lisbon", "America/New_York",
    "America/Chicago", "America/Los_Angeles", "Asia/Dubai", "Asia/Singapore",
    "Australia/Sydney", "UTC",
)  # fmt: skip


def zone_for(location: str) -> str:
    """The IANA zone for "Gurugram, India" or "Lisbon", city first and then country; "" when the
    place is not in the table (the United States as a whole spans several zones: not guessed)."""
    parts = [p.strip().lower() for p in location.split(",") if p.strip()]
    for part in (*parts, *reversed(parts)):
        if part in ZONE_OF:
            return ZONE_OF[part]
    return ""


# Older names for zones, as browsers and résumés still give them.
ALIASES: dict[str, str] = {
    "asia/calcutta": "Asia/Kolkata", "asia/saigon": "Asia/Ho_Chi_Minh",
    "asia/katmandu": "Asia/Kathmandu", "asia/rangoon": "Asia/Yangon",
    "asia/dacca": "Asia/Dhaka", "europe/kiev": "Europe/Kyiv",
    "us/pacific": "America/Los_Angeles", "us/eastern": "America/New_York",
    "us/central": "America/Chicago", "us/mountain": "America/Denver",
    "ist": "Asia/Kolkata",
}  # fmt: skip


def canonical_zone(name: str) -> str:
    """The current IANA name for a zone name or an old alias; anything else comes back unchanged."""
    if not isinstance(name, str):
        return name
    return ALIASES.get(name.strip().lower(), name.strip())


def canonical_overlap(text: str) -> str:
    """An overlap choice with any old zone name in it made current."""
    return re.sub(r"[A-Za-z]+/[A-Za-z_]+", lambda m: canonical_zone(m.group(0)), text)
