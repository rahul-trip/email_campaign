"""Which links of a site are worth a read: pure ranking, same website only."""

from __future__ import annotations

from outbound.domain.site_pages import (
    OWN_SITE_WORDS,
    SEEKER_LEAD_WORDS,
    SELLER_LEAD_WORDS,
    pick_pages,
)

BASE = "https://acme.co.uk"


def links(*urls: str) -> list[tuple[str, str]]:
    return [("", u) for u in urls]


def test_customer_and_pricing_pages_rank_ahead_of_about() -> None:
    got = pick_pages(
        links(f"{BASE}/about", f"{BASE}/pricing", f"{BASE}/customers", f"{BASE}/blog"),
        "acme.co.uk", OWN_SITE_WORDS, 5,
    )  # fmt: skip
    assert got == [f"{BASE}/customers", f"{BASE}/pricing", f"{BASE}/about"]


def test_only_the_same_registrable_domain_counts_and_subdomains_are_kept() -> None:
    got = pick_pages(
        links("https://other.example/customers", "https://www.acme.co.uk/pricing",
              "https://evil-acme.com/pricing", "https://docs.acme.co.uk/solutions"),
        "acme.co.uk", OWN_SITE_WORDS, 5,
    )  # fmt: skip
    assert got == ["https://acme.co.uk/pricing", "https://docs.acme.co.uk/solutions"]


def test_duplicates_read_pages_assets_and_noise_are_dropped() -> None:
    got = pick_pages(
        [
            ("", f"{BASE}/customers"),
            ("Customers", f"{BASE}/customers/#top"),
            ("", f"{BASE}/pricing?ref=nav"),
            ("", f"{BASE}/pricing.pdf"),
            ("", f"{BASE}/customers/login"),
            ("", f"{BASE}/privacy-policy-customers"),
            ("", f"{BASE}/case-studies/a/b/c"),
            ("", "mailto:sales@acme.co.uk"),
        ],
        "acme.co.uk", OWN_SITE_WORDS, 5, exclude=[f"{BASE}/pricing/"],
    )  # fmt: skip
    assert got == [f"{BASE}/customers"]


def test_careers_pages_are_left_out_for_sellers_and_wanted_for_job_seekers() -> None:
    pages = links(f"{BASE}/careers", f"{BASE}/engineering", f"{BASE}/customers")
    assert pick_pages(pages, "acme.co.uk", SELLER_LEAD_WORDS, 5) == [f"{BASE}/customers"]
    assert pick_pages(pages, "acme.co.uk", SEEKER_LEAD_WORDS, 5, allow_careers=True) == [
        f"{BASE}/careers",
        f"{BASE}/engineering",
    ]


def test_the_limit_applies_and_the_order_never_depends_on_the_input_order() -> None:
    urls = [f"{BASE}/customers", f"{BASE}/clients", f"{BASE}/pricing", f"{BASE}/solutions"]
    a = pick_pages(links(*urls), "acme.co.uk", OWN_SITE_WORDS, 2)
    b = pick_pages(links(*reversed(urls)), "acme.co.uk", OWN_SITE_WORDS, 2)
    assert a == b == [f"{BASE}/customers", f"{BASE}/clients"]
    assert pick_pages(links(*urls), "acme.co.uk", OWN_SITE_WORDS, 0) == []
    assert pick_pages(links(*urls), "", OWN_SITE_WORDS, 3) == []


def test_the_words_of_a_link_count_as_well_as_its_path() -> None:
    got = pick_pages([("Case studies", f"{BASE}/resources/p1")], "acme.co.uk", OWN_SITE_WORDS, 3)
    assert got == [f"{BASE}/resources/p1"]
