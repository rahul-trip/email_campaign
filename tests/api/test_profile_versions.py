"""Nothing a person saved as their profile is lost: every save keeps what it replaced, an earlier
version can be put back, and a repeated setup that keeps what is saved never lets a blank answer
wipe a field."""

from __future__ import annotations

from typing import Any

from tests.api.conftest import Api


def _versions(api: Api, kind: str) -> list[dict[str, Any]]:
    return [v for v in api.get("/api/settings/profile-versions").json() if v["kind"] == kind]


def test_a_save_keeps_the_old_profile_and_it_can_be_put_back(api: Api) -> None:
    api.put("/api/settings/sender-profile", json={"legal_name": "First Name Ltd"})
    api.put("/api/settings/sender-profile", json={"legal_name": "Second Name Ltd"})
    older = _versions(api, "sender_profile")
    assert older and older[0]["data"]["legal_name"] == "First Name Ltd"
    back = api.post(f"/api/settings/profile-versions/{older[0]['id']}/restore")
    assert back.status_code == 200
    assert api.get("/api/settings/sender-profile").json()["legal_name"] == "First Name Ltd"
    # the restore kept the one it replaced, so nothing is lost either way
    assert _versions(api, "sender_profile")[0]["data"]["legal_name"] == "Second Name Ltd"


def test_a_campaigns_brief_and_titles_are_kept_and_restored(api: Api) -> None:
    cid = api.post(
        "/api/settings/campaigns", json={"name": "kept", "target_titles": ["CEO"]}
    ).json()["id"]
    api.patch(f"/api/settings/campaigns/{cid}", json={"target_titles": ["CTO"]})
    older = [v for v in _versions(api, "campaign") if v["campaign_id"] == cid]
    assert older[0]["data"]["target_titles"] == ["CEO"]
    api.post(f"/api/settings/profile-versions/{older[0]['id']}/restore")
    found = next(c for c in api.get("/api/settings/campaigns").json() if c["id"] == cid)
    assert found["target_titles"] == ["CEO"]


def test_an_unknown_version_is_refused(api: Api) -> None:
    refused = api.post("/api/settings/profile-versions/nope/restore")
    assert 400 <= refused.status_code < 500


def test_keep_mode_never_lets_a_blank_answer_wipe_a_saved_field(api: Api) -> None:
    api.put("/api/settings/sender-profile", json={"legal_name": "Kept Ltd", "mission": "We fix X"})
    assert api.post("/api/setup/reopen").json()["reopen_mode"] == "keep"
    api.put("/api/settings/sender-profile", json={"legal_name": "", "mission": "We fix Y"})
    profile = api.get("/api/settings/sender-profile").json()
    assert profile["legal_name"] == "Kept Ltd"  # the blank did not wipe it
    assert profile["mission"] == "We fix Y"  # a new answer wins


def test_fresh_mode_lets_a_person_replace_and_clear_and_skip_ends_it(api: Api) -> None:
    api.put("/api/settings/sender-profile", json={"legal_name": "Old Ltd"})
    assert api.put("/api/setup/reopen", json={"mode": "fresh"}).status_code == 409  # not open
    api.post("/api/setup/reopen")
    assert api.put("/api/setup/reopen", json={"mode": "fresh"}).json()["reopen_mode"] == "fresh"
    api.put("/api/settings/sender-profile", json={"legal_name": ""})
    assert api.get("/api/settings/sender-profile").json().get("legal_name", "") == ""
    # ...and the old one is still there to put back
    assert _versions(api, "sender_profile")[0]["data"]["legal_name"] == "Old Ltd"
    done = api.post("/api/setup/reopen/finish").json()
    assert "reopened" not in done and "reopen_mode" not in done
