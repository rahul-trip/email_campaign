"""GLEIF: the other companies of an employer's legal group, from the LEI register.

Docs: https://api.gleif.org/docs. No key. The data is CC0 1.0
(https://www.gleif.org/en/meta/lei-data-terms-of-use/). The only thing sent is a company name,
then identifiers GLEIF itself returned. GLEIF holds no websites.

A group is given only when exactly one active company's legal name is the name asked for
(case, punctuation and legal suffixes aside); anything less certain gives nothing.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

from outbound.providers.corporate_groups import normalise_name
from outbound.providers.errors import ProviderError
from outbound.providers.http import HttpClient
from outbound.providers.ports import GroupMember

BASE_URL = "https://api.gleif.org/api/v1"
MAX_MEMBERS = 20
# The API's largest page. With more name matches than this, the right one cannot be told apart.
_MAX_MATCHES = 200
_TIMEOUT_SECONDS = 8.0
_LEI = re.compile(r"[A-Z0-9]{20}")


class GleifGroups:
    name = "gleif"

    def __init__(self, *, client: httpx.Client | None = None) -> None:
        self._http = HttpClient(
            self.name,
            BASE_URL,
            headers={"Accept": "application/vnd.api+json"},
            timeout=_TIMEOUT_SECONDS,
            attempts=1,  # a person is waiting; without an answer they get today's proposals
            client=client,
        )

    def members(self, legal_name: str) -> list[GroupMember]:
        wanted = normalise_name(legal_name)
        # A comma means "or" and an asterisk a wildcard in the filter: neither is sent.
        asked = " ".join(re.sub(r"[,*]", " ", legal_name).split())
        if not wanted or not asked:
            return []
        found = self._http.get_object(
            "/lei-records",
            {"filter[entity.legalName]": asked, "page[size]": _MAX_MATCHES},
        )
        if _total(found) > _MAX_MATCHES:
            return []
        matches = [r for r in _records(found) if normalise_name(r[1]) == wanted]
        if len(matches) != 1:
            return []
        own, _, relations = matches[0]
        root, group = own, matches[0][1]
        members: list[GroupMember] = []
        if _links(relations, "ultimate-parent").get("lei-record"):
            parents = _records(self._http.get_object(f"/lei-records/{own}/ultimate-parent"))
            if not parents:
                return []
            root, group, _ = parents[0]
            members.append(GroupMember(name=group, group=group))
        try:
            children = self._http.get_object(
                f"/lei-records/{root}/ultimate-children", {"page[size]": MAX_MEMBERS + 1}
            )
        except ProviderError as error:
            if error.status_code != 404:  # 404: nothing reported under it
                raise
        else:
            members += [
                GroupMember(name=name, group=group)
                for lei, name, _ in _records(children)
                if lei != own
            ]
        return members[:MAX_MEMBERS]


def _records(payload: dict[str, Any]) -> list[tuple[str, str, Any]]:
    """``(lei, legal name, relationships)`` of each active company, funds left out. ``data`` is
    a list for a search and one object for a parent."""
    data = payload.get("data")
    out: list[tuple[str, str, Any]] = []
    rows: list[Any] = data if isinstance(data, list) else [data]
    for row in rows:
        try:
            lei = str(row["id"])
            entity = row["attributes"]["entity"]
            name = str(entity["legalName"]["name"]).strip()
            live = entity.get("status") == "ACTIVE" and entity.get("category") != "FUND"
        except (KeyError, TypeError, AttributeError):
            continue
        if live and name and _LEI.fullmatch(lei):
            out.append((lei, name, row.get("relationships")))
    return out


def _total(payload: dict[str, Any]) -> int:
    try:
        return int(payload["meta"]["pagination"]["total"])
    except (KeyError, TypeError, ValueError):
        return 0


def _links(relations: Any, name: str) -> dict[str, Any]:
    try:
        links = relations[name]["links"]
    except (KeyError, TypeError):
        return {}
    return links if isinstance(links, dict) else {}
