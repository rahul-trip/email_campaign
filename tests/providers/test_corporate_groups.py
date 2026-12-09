import json

import pytest

from outbound.domain.domains import registrable_domain
from outbound.providers.corporate_groups import DATA_FILE, group_for, load_groups, normalise_name


def test_every_group_has_a_domain_or_an_explicit_unverified_list() -> None:
    for row in json.loads(DATA_FILE.read_text(encoding="utf-8"))["groups"]:
        assert row["domains"] or row.get("unverified"), row["name"]
        assert not set(row["domains"]) & set(row.get("unverified", [])), row["name"]
        # An unverified domain is kept for the record and never proposed.
        proposed = {p.domain for p in group_for(row["name"])}
        assert not proposed & set(row.get("unverified", []))


@pytest.mark.parametrize(
    "name",
    [
        "Flipkart",
        "  flipkart internet pvt. ltd. ",
        "Walmart Inc.",
        "Myntra Designs Private Limited",
    ],
)
def test_a_member_proposes_the_whole_group(name: str) -> None:
    proposals = group_for(name)
    assert {p.group for p in proposals} == {"Walmart"}
    assert {"walmart.com", "flipkart.com", "myntra.com"} <= {p.domain for p in proposals}


@pytest.mark.parametrize(
    "name", ["", "Ltd", "Tatami Software", "Examplecorp Tata Traders", "Jiovanni", "Reliance"]
)
def test_part_of_a_name_never_matches(name: str) -> None:
    assert group_for(name) == []


def test_normalising() -> None:
    assert normalise_name("Mahindra & Mahindra Ltd.") == "mahindra and mahindra"
    assert normalise_name("Example (India) Private Limited") == "example"
    assert normalise_name("Coal India Limited") == "coal india"
    assert group_for("Larsen & Toubro Limited")


def test_the_list_has_no_clashes() -> None:
    groups = load_groups()
    domains = [d for g in groups for d in g.domains]
    assert len(domains) == len(set(domains))
    assert all(registrable_domain(d) == d for d in domains)
    owner: dict[str, str] = {}
    for g in groups:
        for n in (g.name, *g.aliases):
            assert owner.setdefault(normalise_name(n), g.name) == g.name


def test_indian_bank_endings_keep_banks_apart() -> None:
    assert registrable_domain("www.hdfc.bank.in") == "hdfc.bank.in"
    assert registrable_domain("icici.bank.in") == "icici.bank.in"
    assert registrable_domain("example.fin.in") == "example.fin.in"
