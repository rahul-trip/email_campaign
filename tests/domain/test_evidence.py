from outbound.domain.evidence import evidence_source, find_page, from_their_site, is_homepage

D = "acme.co.uk"
PAGES = {
    "https://acme.co.uk": "Acme runs the Leeds grid for everyone.",
    "https://www.acme.co.uk/careers": "We are hiring two data scientists for the grid project.",
    "https://news.example.org/acme": "Acme opens a new depot in Leeds this spring.",
}


def test_homepages_are_recognised() -> None:
    for url in (
        "https://acme.co.uk",
        "https://www.acme.co.uk/",
        "http://acme.co.uk/index.html?x=1#y",
    ):
        assert is_homepage(url, D)
    assert not is_homepage("https://acme.co.uk/careers", D)
    assert not is_homepage("https://other.com", D)


def test_a_quote_found_on_a_deep_page_gives_that_page() -> None:
    ev = "“hiring two data scientists  for the GRID project”"
    assert find_page(ev, PAGES, D) == "https://www.acme.co.uk/careers"
    assert (
        evidence_source("https://acme.co.uk", ev, PAGES, PAGES, D)
        == "https://www.acme.co.uk/careers"
    )


def test_a_quote_only_on_the_homepage_gives_nothing() -> None:
    ev = "runs the Leeds grid for everyone"
    assert evidence_source("https://acme.co.uk", ev, PAGES, PAGES, D) == ""
    assert from_their_site("https://acme.co.uk", ev, PAGES, D, "")
    assert from_their_site("", ev, PAGES, D, "")


def test_an_unknown_url_is_dropped_and_a_known_third_party_url_kept() -> None:
    ev = "something nobody read anywhere"
    assert evidence_source("https://acme.co.uk/made-up", ev, PAGES, PAGES, D) == ""
    third = "https://news.example.org/acme"
    assert evidence_source(third, "a depot", PAGES, PAGES, D) == third


def test_no_evidence_means_no_link() -> None:
    assert evidence_source("https://acme.co.uk/careers", "", PAGES, PAGES, D) == ""


def test_discovery_sources_are_never_linked() -> None:
    pages = {"https://news.ycombinator.com/item?id=1": "Acme is hiring grid engineers now"}
    assert evidence_source("", "Acme is hiring grid engineers now", pages, pages, D) == ""
