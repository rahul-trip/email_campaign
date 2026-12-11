from outbound.domain.activity import ActivityEvent
from outbound.domain.activity_catalogue import (
    CATALOGUE,
    FEATURES,
    GROUPS,
    entry,
    events_for_feature,
    prop_label,
)


def test_every_event_has_an_entry() -> None:
    assert set(CATALOGUE) == {e.value for e in ActivityEvent}


def test_groups_and_features_are_known_and_features_used() -> None:
    groups = {k for k, _ in GROUPS}
    features = {k for k, _ in FEATURES}
    assert {k.group for k in CATALOGUE.values()} <= groups
    used = {k.feature for k in CATALOGUE.values() if k.feature}
    assert used <= features
    assert features <= used


def test_unknown_event_falls_back() -> None:
    kind = entry("some_new_thing")
    assert (kind.label, kind.group, kind.feature) == ("Some new thing", "other", None)
    assert prop_label("some_key") == "Some key"


def test_find_people_feature() -> None:
    assert "people_search_started" in events_for_feature("find_people")
