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
