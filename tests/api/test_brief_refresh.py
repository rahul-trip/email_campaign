"""The campaign page suggests drafting the brief again when the profile changed (decision 106)."""

from __future__ import annotations

from typing import Any

from tests.api.conftest import Api


def campaign(api: Api, cid: str) -> dict[str, Any]:
    return next(c for c in api.get("/api/settings/campaigns").json() if c["id"] == cid)


def change_profile(api: Api, note: str) -> None:
    profile = api.get("/api/settings/sender-profile").json()
    profile.pop("avoid_proposals", None)
    profile["mission"] = note
    assert api.put("/api/settings/sender-profile", json=profile).status_code == 200


def drafted(api: Api) -> str:
    cid = api.post(
        "/api/settings/campaigns", json={"name": "expo", "target_titles": ["CTO"]}
    ).json()["id"]
    assert api.post(f"/api/settings/campaigns/{cid}/brief/regenerate").status_code == 200
    return str(cid)


def test_a_fresh_brief_is_not_flagged(api: Api) -> None:
    cid = drafted(api)
    assert campaign(api, cid)["brief_profile_changed"] is False


def test_a_profile_change_flags_the_brief_and_a_redraft_clears_it(api: Api) -> None:
    cid = drafted(api)
    change_profile(api, "We now sell something quite different.")
    assert campaign(api, cid)["brief_profile_changed"] is True
    again = api.post(f"/api/settings/campaigns/{cid}/brief/regenerate").json()
    assert again["brief_profile_changed"] is False
    assert campaign(api, cid)["brief_profile_changed"] is False


def test_editing_the_brief_does_not_clear_the_flag(api: Api) -> None:
    cid = drafted(api)
    change_profile(api, "Another offer entirely.")
    edited = api.patch(
        f"/api/settings/campaigns/{cid}", json={"icp_brief": {"keywords": ["wind"]}}
    ).json()
    assert edited["brief_profile_changed"] is True
    assert campaign(api, cid)["brief_profile_changed"] is True


def test_dismissing_is_kept_on_the_server_until_the_profile_changes_again(api: Api) -> None:
    cid = drafted(api)
    change_profile(api, "Offer two.")
    dismissed = api.post(f"/api/settings/campaigns/{cid}/brief/dismiss-refresh")
    assert dismissed.status_code == 200 and dismissed.json()["brief_profile_changed"] is False
    assert campaign(api, cid)["brief_profile_changed"] is False
    change_profile(api, "Offer three.")
    assert campaign(api, cid)["brief_profile_changed"] is True


def test_a_brief_never_drafted_here_is_not_flagged(api: Api) -> None:
    cid = api.post(
        "/api/settings/campaigns", json={"name": "plain", "target_titles": ["CTO"]}
    ).json()["id"]
    change_profile(api, "Offer.")
    assert campaign(api, cid)["brief_profile_changed"] is False
