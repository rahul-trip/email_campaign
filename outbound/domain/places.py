"""Names of places, for noticing when a text says where a person is (no I/O, no dependency).

``sender_claims`` uses these as a second net beside its patterns: every country, the demonyms
people give for themselves, about 190 large cities (weighted to India, Europe, North America,
South-East Asia and the Gulf) and the common short forms (UK, US, UAE, NCR). Continents and
regions are listed apart: they are never a claim ("overlap with Europe"). Some names are also
ordinary words or first names (Turkey, Jordan, Georgia, Chad, Reading, Nice, Mobile, Polish);
those are ``AMBIGUOUS`` and count only in a clearly locative phrase, with a capital letter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

COUNTRIES = frozenset(
    """afghanistan albania algeria andorra angola argentina armenia australia austria azerbaijan
    bahamas bahrain bangladesh barbados belarus belgium belize benin bhutan bolivia bosnia
    botswana brazil brunei bulgaria burkina burundi cambodia cameroon canada chad chile china
    colombia comoros congo croatia cuba cyprus czechia denmark djibouti dominica ecuador egypt
    eritrea estonia eswatini ethiopia fiji finland france gabon gambia georgia germany ghana
    greece grenada guatemala guinea guyana haiti honduras hungary iceland india indonesia iran
    iraq ireland israel italy jamaica japan jordan kazakhstan kenya kiribati kosovo kuwait
    kyrgyzstan laos latvia lebanon lesotho liberia libya liechtenstein lithuania luxembourg
    madagascar malawi malaysia maldives mali malta mauritania mauritius mexico moldova monaco
    mongolia montenegro morocco mozambique myanmar namibia nauru nepal netherlands nicaragua
    niger nigeria norway oman pakistan palau palestine panama paraguay peru philippines poland
    portugal qatar romania russia rwanda samoa senegal serbia seychelles singapore slovakia
    slovenia somalia spain sudan suriname sweden switzerland syria taiwan tajikistan tanzania
    thailand togo tonga tunisia turkey turkmenistan tuvalu uganda ukraine uruguay uzbekistan
    vanuatu venezuela vietnam yemen zambia zimbabwe""".split()  # noqa: SIM905
) | {
    "united kingdom", "united states", "united arab emirates", "south africa", "south korea",
    "north korea", "new zealand", "sri lanka", "saudi arabia", "costa rica", "el salvador",
    "dominican republic", "czech republic", "ivory coast", "papua new guinea", "hong kong",
    "great britain", "england", "scotland", "wales", "northern ireland", "the netherlands",
    "north macedonia", "south sudan", "sierra leone", "burma", "holland", "bahrein",
}  # fmt: skip

# What people call themselves -> the country it says.
DEMONYMS: dict[str, str] = {
    "afghan": "afghanistan", "albanian": "albania", "algerian": "algeria",
    "american": "united states", "argentine": "argentina", "argentinian": "argentina",
    "armenian": "armenia", "australian": "australia", "austrian": "austria",
    "bangladeshi": "bangladesh", "belgian": "belgium", "bolivian": "bolivia",
    "brazilian": "brazil", "british": "united kingdom", "briton": "united kingdom",
    "bulgarian": "bulgaria", "cambodian": "cambodia", "cameroonian": "cameroon",
    "canadian": "canada", "chilean": "chile", "chinese": "china", "colombian": "colombia",
    "croatian": "croatia", "cuban": "cuba", "cypriot": "cyprus", "czech": "czechia",
    "danish": "denmark", "dutch": "netherlands", "ecuadorian": "ecuador", "egyptian": "egypt",
    "emirati": "united arab emirates", "estonian": "estonia", "ethiopian": "ethiopia",
    "filipino": "philippines", "finnish": "finland", "french": "france", "georgian": "georgia",
    "german": "germany", "ghanaian": "ghana", "greek": "greece", "hungarian": "hungary",
    "icelandic": "iceland", "indian": "india", "indonesian": "indonesia", "iranian": "iran",
    "iraqi": "iraq", "irish": "ireland", "israeli": "israel", "italian": "italy",
    "jamaican": "jamaica", "japanese": "japan", "jordanian": "jordan", "kazakh": "kazakhstan",
    "kenyan": "kenya", "korean": "south korea", "kuwaiti": "kuwait", "latvian": "latvia",
    "lebanese": "lebanon", "lithuanian": "lithuania", "malaysian": "malaysia",
    "mexican": "mexico", "moroccan": "morocco", "nepali": "nepal", "nepalese": "nepal",
    "nigerian": "nigeria", "norwegian": "norway", "omani": "oman", "pakistani": "pakistan",
    "peruvian": "peru", "polish": "poland", "portuguese": "portugal", "qatari": "qatar",
    "romanian": "romania", "russian": "russia", "saudi": "saudi arabia", "scottish": "scotland",
    "serbian": "serbia", "singaporean": "singapore", "slovak": "slovakia",
    "slovenian": "slovenia", "spanish": "spain", "sudanese": "sudan", "swedish": "sweden",
    "swiss": "switzerland", "syrian": "syria", "taiwanese": "taiwan", "thai": "thailand",
    "tunisian": "tunisia", "turkish": "turkey", "ugandan": "uganda", "ukrainian": "ukraine",
    "uruguayan": "uruguay", "venezuelan": "venezuela", "vietnamese": "vietnam",
    "welsh": "wales", "zimbabwean": "zimbabwe", "sri lankan": "sri lanka",
    "south african": "south africa", "new zealander": "new zealand", "kiwi": "new zealand",
}  # fmt: skip

# Large cities -> their country (as COUNTRIES names it). Weighted to India, Europe, North
# America, South-East Asia and the Gulf.
CITIES: dict[str, str] = {
    # India
    "bengaluru": "india", "bangalore": "india", "mumbai": "india", "bombay": "india",
    "delhi": "india", "new delhi": "india", "gurugram": "india", "gurgaon": "india",
    "noida": "india", "hyderabad": "india", "pune": "india", "chennai": "india",
    "kolkata": "india", "calcutta": "india", "ahmedabad": "india", "jaipur": "india",
    "kochi": "india", "cochin": "india", "thiruvananthapuram": "india", "trivandrum": "india",
    "coimbatore": "india", "indore": "india", "chandigarh": "india", "lucknow": "india",
    "nagpur": "india", "surat": "india", "bhubaneswar": "india", "visakhapatnam": "india",
    "mysuru": "india", "mysore": "india", "goa": "india", "vadodara": "india", "kanpur": "india",
    "patna": "india", "bhopal": "india", "mangalore": "india", "madurai": "india",
    # Indian states and union territories, and two US regions people name as home
    "andhra pradesh": "india", "arunachal pradesh": "india", "assam": "india", "bihar": "india",
    "chhattisgarh": "india", "gujarat": "india", "haryana": "india",
    "himachal pradesh": "india", "jharkhand": "india", "karnataka": "india", "kerala": "india",
    "madhya pradesh": "india", "maharashtra": "india", "manipur": "india",
    "meghalaya": "india", "mizoram": "india", "nagaland": "india", "odisha": "india",
    "orissa": "india", "punjab": "india", "rajasthan": "india", "sikkim": "india",
    "tamil nadu": "india", "telangana": "india", "tripura": "india", "uttar pradesh": "india",
    "uttarakhand": "india", "west bengal": "india", "puducherry": "india",
    "pondicherry": "india", "ladakh": "india", "jammu and kashmir": "india",
    "lakshadweep": "india", "andaman and nicobar": "india",
    "bay area": "united states", "silicon valley": "united states",
    # Pakistan, Bangladesh, Sri Lanka, Nepal
    "karachi": "pakistan", "lahore": "pakistan", "islamabad": "pakistan", "dhaka": "bangladesh",
    "colombo": "sri lanka", "kathmandu": "nepal",
    # UK and Ireland
    "london": "united kingdom", "manchester": "united kingdom", "birmingham": "united kingdom",
    "leeds": "united kingdom", "glasgow": "united kingdom", "edinburgh": "united kingdom",
    "liverpool": "united kingdom", "bristol": "united kingdom", "sheffield": "united kingdom",
    "cardiff": "united kingdom", "belfast": "united kingdom", "newcastle": "united kingdom",
    "nottingham": "united kingdom", "cambridge": "united kingdom", "oxford": "united kingdom",
    "dublin": "ireland", "cork": "ireland", "galway": "ireland",
    # Europe
    "berlin": "germany", "munich": "germany", "hamburg": "germany", "frankfurt": "germany",
    "cologne": "germany", "stuttgart": "germany", "dusseldorf": "germany", "paris": "france",
    "lyon": "france", "marseille": "france", "toulouse": "france", "madrid": "spain",
    "barcelona": "spain", "valencia": "spain", "seville": "spain", "lisbon": "portugal",
    "porto": "portugal", "rome": "italy", "milan": "italy", "turin": "italy", "naples": "italy",
    "amsterdam": "netherlands", "rotterdam": "netherlands", "utrecht": "netherlands",
    "eindhoven": "netherlands", "the hague": "netherlands", "brussels": "belgium",
    "antwerp": "belgium", "zurich": "switzerland", "geneva": "switzerland",
    "basel": "switzerland", "vienna": "austria", "stockholm": "sweden",
    "gothenburg": "sweden", "malmo": "sweden", "oslo": "norway", "bergen": "norway",
    "copenhagen": "denmark", "aarhus": "denmark", "helsinki": "finland", "tallinn": "estonia",
    "riga": "latvia", "vilnius": "lithuania", "warsaw": "poland", "krakow": "poland",
    "wroclaw": "poland", "gdansk": "poland", "prague": "czechia", "brno": "czechia",
    "budapest": "hungary", "bucharest": "romania", "cluj": "romania", "sofia": "bulgaria",
    "athens": "greece", "belgrade": "serbia", "zagreb": "croatia", "kyiv": "ukraine",
    "kiev": "ukraine", "istanbul": "turkey", "ankara": "turkey", "moscow": "russia",
    "reykjavik": "iceland", "luxembourg": "luxembourg", "bratislava": "slovakia",
    "ljubljana": "slovenia",
    # North America
    "new york": "united states", "nyc": "united states", "san francisco": "united states",
    "los angeles": "united states", "seattle": "united states", "boston": "united states",
    "chicago": "united states", "austin": "united states", "dallas": "united states",
    "houston": "united states", "atlanta": "united states", "miami": "united states",
    "denver": "united states", "portland": "united states", "san diego": "united states",
    "san jose": "united states", "philadelphia": "united states", "washington": "united states",
    "phoenix": "united states", "detroit": "united states", "minneapolis": "united states",
    "pittsburgh": "united states", "raleigh": "united states", "las vegas": "united states",
    "toronto": "canada", "vancouver": "canada", "montreal": "canada", "ottawa": "canada",
    "calgary": "canada", "waterloo": "canada", "mexico city": "mexico",
    "guadalajara": "mexico", "monterrey": "mexico",
    # South-East Asia and the Far East
    "singapore": "singapore", "kuala lumpur": "malaysia", "penang": "malaysia",
    "jakarta": "indonesia", "bali": "indonesia", "bangkok": "thailand",
    "manila": "philippines", "cebu": "philippines", "hanoi": "vietnam",
    "ho chi minh city": "vietnam", "saigon": "vietnam", "phnom penh": "cambodia",
    "hong kong": "hong kong", "shenzhen": "china", "shanghai": "china", "beijing": "china",
    "guangzhou": "china", "hangzhou": "china", "taipei": "taiwan", "tokyo": "japan",
    "osaka": "japan", "kyoto": "japan", "seoul": "south korea", "busan": "south korea",
    # The Gulf and the Middle East
    "dubai": "united arab emirates", "abu dhabi": "united arab emirates",
    "sharjah": "united arab emirates", "doha": "qatar", "riyadh": "saudi arabia",
    "jeddah": "saudi arabia", "manama": "bahrain", "muscat": "oman", "kuwait city": "kuwait",
    "tel aviv": "israel", "jerusalem": "israel", "amman": "jordan", "beirut": "lebanon",
    "cairo": "egypt", "tehran": "iran", "baghdad": "iraq",
    # Africa, Oceania, South America
    "lagos": "nigeria", "abuja": "nigeria", "nairobi": "kenya", "johannesburg": "south africa",
    "cape town": "south africa", "accra": "ghana", "kigali": "rwanda", "casablanca": "morocco",
    "sydney": "australia", "melbourne": "australia", "brisbane": "australia",
    "perth": "australia", "auckland": "new zealand", "wellington": "new zealand",
    "sao paulo": "brazil", "rio de janeiro": "brazil", "buenos aires": "argentina",
    "santiago": "chile", "bogota": "colombia", "medellin": "colombia", "lima": "peru",
}  # fmt: skip

# Short forms and what they stand for.
SHORT_FORMS: dict[str, str] = {
    "UK": "united kingdom", "U.K.": "united kingdom", "US": "united states",
    "U.S.": "united states", "USA": "united states", "U.S.A.": "united states",
    "UAE": "united arab emirates", "NCR": "india", "KSA": "saudi arabia",
}  # fmt: skip

# Never a claim: continents, regions and blocs ("overlap with Europe").
REGIONS = frozenset(
    {
        "europe", "asia", "africa", "oceania", "antarctica", "north america", "south america",
        "latin america", "emea", "apac", "eu", "european union", "the gulf", "gulf",
        "middle east", "southeast asia", "south-east asia", "south asia", "east asia",
        "scandinavia", "nordics", "the nordics", "benelux", "dach", "the caribbean",
        "the americas", "americas",
    }
)  # fmt: skip

# Also ordinary words, first names or other things: counted only after a locative word
# ("in", "from", "near", "based in") and written with a capital letter.
AMBIGUOUS_PLACES = frozenset(
    {
        "turkey", "jordan", "georgia", "chad", "reading", "nice", "mobile", "chile", "bath",
        "derby", "salem", "orange", "providence", "victoria", "charlotte", "austin", "florence",
        "phoenix", "jackson", "lincoln", "washington", "wellington", "perth", "cork", "goa",
        "bali", "cambridge", "oxford", "newcastle", "birmingham", "portland", "paris", "lima",
        "niger", "guinea", "samoa", "mali", "togo", "cuba", "peru", "iran", "rome", "nairobi",
    }
)  # fmt: skip
AMBIGUOUS_DEMONYMS = frozenset({"polish", "french", "dutch", "turkish", "welsh", "swiss", "thai"})


def _alternation(names: list[str]) -> str:
    return "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))


_PLACE = re.compile(
    rf"(?<![\w-])({_alternation([*COUNTRIES, *CITIES, *REGIONS])})(?![\w]|-(?!based))",
    re.IGNORECASE,
)
_DEMONYM = re.compile(rf"(?<![\w-])({_alternation(list(DEMONYMS))})(?![\w])", re.IGNORECASE)
_SHORT = re.compile(
    r"(?<![\w.])(" + _alternation(list(SHORT_FORMS)) + r")(?![\w])"
)  # case-sensitive: "us" is a word


@dataclass(frozen=True)
class Mention:
    kind: str  # "place" or "demonym"
    text: str  # as written
    name: str  # as listed: lower case, the country for a demonym
    start: int
    end: int


def country_of(name: str) -> str | None:
    """The country a listed city or short form is in; a country is its own."""
    key = name.lower().strip()
    if key in COUNTRIES:
        return key
    return CITIES.get(key) or {k.lower(): v for k, v in SHORT_FORMS.items()}.get(key)


def mentions(sentence: str, *, any_case: bool = False) -> list[Mention]:
    """Every listed country, city, short form and demonym in ``sentence``, as written. Regions
    are left out. A name that is also an ordinary word is kept only when a capital letter and a
    locative word ("in", "from", "near", "at", "based in") go with it."""
    found: list[Mention] = []
    for m in _PLACE.finditer(sentence):
        name = m.group(1).lower()
        if name in REGIONS:
            continue
        if name in AMBIGUOUS_PLACES and not (
            (any_case or m.group(1)[0].isupper()) and _locative(sentence, m)
        ):
            continue
        found.append(Mention("place", m.group(1), name, m.start(1), m.end(1)))
    for m in _SHORT.finditer(sentence):
        found.append(Mention("place", m.group(1), m.group(1).lower(), m.start(1), m.end(1)))
    for m in _DEMONYM.finditer(sentence):
        name = m.group(1).lower()
        if not (any_case or m.group(1)[0].isupper()):
            continue  # "french fries", "polish the code"
        if name in AMBIGUOUS_DEMONYMS and _sentence_start(sentence, m.start(1)):
            continue
        found.append(Mention("demonym", m.group(1), name, m.start(1), m.end(1)))
    return sorted(found, key=lambda x: x.start)


_LOCATIVE = re.compile(r"\b(?:in|from|near|at|around|outside|out of|based in)\s+(?:the\s+)?$", re.I)


def _locative(sentence: str, m: re.Match[str]) -> bool:
    return bool(_LOCATIVE.search(sentence[: m.start(1)]))


def locative_before(sentence: str, start: int) -> bool:
    """Whether the words just before ``start`` are "in", "from", "near", "based in"..."""
    return bool(_LOCATIVE.search(sentence[:start]))


def _sentence_start(sentence: str, start: int) -> bool:
    return not sentence[:start].strip(" \"'(“")
