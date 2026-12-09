from zoneinfo import available_timezones

from outbound.domain.suggestions import CORPORATE_CITIES
from outbound.domain.timezones import COMMON_ZONES, ZONE_OF, zone_for


def test_every_zone_in_the_table_is_real() -> None:
    assert set(ZONE_OF.values()) <= available_timezones()
    assert set(COMMON_ZONES) <= available_timezones()


def test_every_offered_corporate_city_has_a_zone() -> None:
    assert all(zone_for(city) for city in CORPORATE_CITIES)


def test_city_then_country() -> None:
    assert zone_for("Gurugram, India") == "Asia/Kolkata"
    assert zone_for("India") == "Asia/Kolkata"
    assert zone_for("Lisbon, Portugal") == "Europe/Lisbon"
    assert zone_for("Nowhere, United States") == ""
    assert zone_for("") == ""


def test_old_zone_names_become_the_current_ones() -> None:
    from outbound.domain.timezones import canonical_zone

    assert canonical_zone("Asia/Calcutta") == "Asia/Kolkata"
    assert canonical_zone(" asia/calcutta ") == "Asia/Kolkata"
    assert canonical_zone("Europe/London") == "Europe/London"
    assert canonical_zone("Mars/Olympus") == "Mars/Olympus"


def test_an_overlap_choice_names_the_current_zone() -> None:
    from outbound.domain.timezones import canonical_overlap

    assert (
        canonical_overlap("At least 4 hours with Asia/Calcutta")
        == "At least 4 hours with Asia/Kolkata"
    )
    assert canonical_overlap("No preference") == "No preference"
