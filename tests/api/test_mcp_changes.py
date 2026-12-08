"""A field the edit tools do not know is refused by name, never dropped."""

import pytest
from pydantic import ValidationError

from outbound.api.mcp.tools_write import BriefChanges, ProfileChanges
from outbound.domain.profile_lists import SENSITIVE_KEYS
from outbound.services.settings import SEEKER_FIELDS, SENDER_FIELDS


def test_the_tool_takes_every_profile_field() -> None:
    # The two sensitive lists are the web app's only: a chat app neither reads nor writes them.
    assert set(ProfileChanges.model_fields) == (SENDER_FIELDS | SEEKER_FIELDS) - SENSITIVE_KEYS


@pytest.mark.parametrize("model", [ProfileChanges, BriefChanges])
def test_an_unknown_field_is_named(model: type[ProfileChanges] | type[BriefChanges]) -> None:
    with pytest.raises(ValidationError, match=r"unknown field.*shoe_size.*Allowed"):
        model.model_validate({"shoe_size": 9})
