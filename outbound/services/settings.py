"""Workspace settings an operator edits: sender profile, campaigns, policies, suppressions."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import available_timezones

from outbound.db.errors import NotFound
from outbound.db.uow import UnitOfWork, UnitOfWorkFactory
from outbound.domain.actors import OPERATOR
from outbound.domain.brief import (
    Brief,
    RuleOut,
    RuleOutRefused,
    rule_out_text,
    with_rule_out,
    without_rule_out,
)
from outbound.domain.candidate import enough_sources
from outbound.domain.domains import registrable_domain
from outbound.domain.entities import Campaign, CountryPolicy, ProfileVersion, Workspace
from outbound.domain.enums import (
    EntityType,
    PolicyRule,
    ProfileVersionKind,
    Provenance,
    SuppressionKind,
    SuppressionReason,
    Track,
    WorkspaceKind,
)
from outbound.domain.profile_lists import (
    AVOID_COMPANIES,
    OURS,
    PRIVATE_TERMS,
    ListRefused,
    avoid_companies,
    private_terms,
    profile_stamp,
    proposed_employers,
    shown_profile,
)
from outbound.domain.profile_versions import (
    CAMPAIGN_PROFILE_FIELDS,
    KEEP,
    keep_filled,
    reopen_mode,
)
from outbound.domain.timezones import MAX_ZONE_LENGTH, canonical_overlap, canonical_zone
from outbound.domain.track import track_of, with_track
from outbound.domain.words import say
from outbound.providers.ports import LlmClient
from outbound.services import defaults
from outbound.services.brief import draft
from outbound.services.candidate import is_job_seeker
from outbound.services.dns_check import (
    COMMON_DKIM_SELECTORS,
    MxLookup,
    TxtLookup,
    check_domain,
    system_lookup,
    system_mx,
)
from outbound.services.voice import say_in
from outbound.stages.policy import country_rules

SENDER_FIELDS = frozenset(
    {
        "company_name", "domain", "industry", "mission", "value_propositions", "technologies",
        "target_verticals", "case_studies", "geographic_focus", "signature_name",
        "signature_title", "legal_name", "postal_address", "registration_details",
        "contact_info", "narrative", "greeting", "outreach_goal", "style_examples",
        "privacy_url", "size_served",
    }
)  # fmt: skip
# Only a job seeker's profile has these (phase 6j); a seller sending one is refused as unknown.
SEEKER_FIELDS = frozenset(
    {
        "years", "notice_period", "overlap_hours", "roles_sought", "location", "timezone",
        PRIVATE_TERMS, AVOID_COMPANIES,  # sensitive: never in the profile file
    }
)  # fmt: skip
SEEKER_TEMPLATE_FIELDS: dict[str, Any] = {
    "years": None, "notice_period": "", "overlap_hours": "", "roles_sought": [], "location": "",
    "timezone": "",
}  # fmt: skip
SEEKER_PREFERENCE_FIELDS = frozenset(
    {"roles_sought", "notice_period", "overlap_hours", "geographic_focus", "timezone"}
)
PREFERENCE_LIMITS = {"notice_period": 80, "overlap_hours": 80, "geographic_focus": 200}
NEEDS_SOURCES = "Add your résumé first (or two of website, LinkedIn and GitHub)."
REVIEWED_KEY = "reviewed_at"
# The fixed format of the downloadable profile file: every key, in the order the screen asks them,
# with what an empty one looks like. A file with other keys is refused when it is uploaded.
TEMPLATE_FIELDS: dict[str, Any] = {
    "legal_name": "", "company_name": "", "domain": "", "postal_address": "", "privacy_url": "",
    "registration_details": "", "contact_info": "", "signature_name": "", "signature_title": "",
    "greeting": "Hi", "industry": "", "mission": "", "narrative": "", "geographic_focus": "",
    "value_propositions": [], "technologies": [], "target_verticals": [], "case_studies": [],
    "size_served": [],
    "outreach_goal": "", "style_examples": [],
}  # fmt: skip


def valid_timezone(value: Any) -> bool:
    """Empty clears it; otherwise a real IANA zone name such as Asia/Kolkata."""
    if value == "":
        return True
    return (
        isinstance(value, str) and len(value) <= MAX_ZONE_LENGTH and value in available_timezones()
    )


TIMEZONE_REFUSED = "Choose a timezone from the list, such as Asia/Kolkata or Europe/London."


def valid_privacy_url(value: Any) -> bool:
    """An https address of at most 300 characters; empty clears the link."""
    if value == "":
        return True
    if not isinstance(value, str) or len(value) > 300 or any(c.isspace() for c in value):
        return False
    parts = urlsplit(value)
    return parts.scheme == "https" and bool(parts.hostname)


def profile_template(
    current: Mapping[str, Any] | None = None, *, job_seeker: bool = False
) -> dict[str, Any]:
    """The profile file: all the keys, empty (or filled from ``current``). A job seeker's has
    five more keys at the end; a seller's is unchanged."""
    have = current or {}
    if job_seeker:  # a person has no privacy page to link
        keys = {**{k: v for k, v in TEMPLATE_FIELDS.items() if k != "privacy_url"}}
        keys.update(SEEKER_TEMPLATE_FIELDS)
    else:
        keys = TEMPLATE_FIELDS
    return {key: have.get(key, empty) for key, empty in keys.items()}


SETTING_FIELDS = frozenset(
    {
        "safe_to_send_only",
        "budget_per_prospect_credits",
        "few_shot_examples",
        "timezone",
        "country_policy_enabled",  # off: no country rule is applied anywhere (suppression is)
        "footer_enabled",  # off: no footer is added to any email
        "email_min_words",
        "email_max_words",
        "auto_discovery",  # off: the worker never searches for companies on its own
        "auto_discovery_per_day",  # searches a day, 1 to 6
        "auto_discovery_review_limit",  # no search while Review holds this many drafts
        "auto_approve_cold",  # on: emails to cold leads (fit 75 or lower) skip Review
        "guess_verified_addresses",  # on: try common address formats, kept only if verified
    }
)


class SettingsError(Exception):
    """The change is not allowed; the message says why."""


@dataclass(frozen=True)
class SuppressionEntry:
    kind: SuppressionKind
    reason: SuppressionReason
    fingerprint: str  # the start of the hash: enough to tell entries apart, no personal data
    created_at: datetime


def keep_avoided_entry(uow: UnitOfWork, domain: str) -> None:
    """The person added this domain to the do-not-contact list themselves: the entry is theirs
    now, so unticking the company on their profile later leaves it there."""
    workspace = uow.workspace()
    rows = (workspace.sender_profile.get(AVOID_COMPANIES) or []) if workspace else []
    root = registrable_domain(domain) or domain.strip().lower()
    if workspace and any(r.get(OURS) and r["domain"] == root for r in rows):
        kept = [{**r, OURS: False} if r["domain"] == root else r for r in rows]
        uow.own_workspace.set_sender_profile({**workspace.sender_profile, AVOID_COMPANIES: kept})


class SettingsService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        workspace_id: str,
        *,
        dns_lookup: TxtLookup = system_lookup,
        mx_lookup: MxLookup | None = None,
        actor: str = OPERATOR,
        llm: LlmClient | None = None,  # drafts a campaign's brief; behind the meter
    ) -> None:
        self._uow = uow_factory
        self._llm = llm
        self._workspace_id = workspace_id
        self._dns = dns_lookup
        # MX is looked up for real only when the TXT lookup is the real one too (tests inject both)
        self._mx = (
            mx_lookup
            if mx_lookup is not None
            else (system_mx if dns_lookup is system_lookup else None)
        )
        self._actor = actor

    # ------------------------------------------------------------------ profile and settings

    def sender_profile(self) -> dict[str, Any]:
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
        if not workspace:
            return {}
        shown = shown_profile(workspace.sender_profile)
        proposals = proposed_employers(workspace.sender_profile)
        # Employers the text names, for the person to confirm: read-only, never saved by us.
        return {**shown, "avoid_proposals": proposals} if proposals else shown

    def profile_versions(self) -> list[ProfileVersion]:
        """Earlier versions of the sender profile and of every campaign's who-we-look-for part,
        newest first: what each save replaced. A sender profile is shown as Settings shows it."""
        with self._uow(self._workspace_id) as uow:
            found = [
                *uow.own_workspace.versions(ProfileVersionKind.SENDER_PROFILE),
                *uow.own_workspace.versions(ProfileVersionKind.CAMPAIGN),
            ]
        shown = [
            replace(v, data=shown_profile(v.data))
            if v.kind is ProfileVersionKind.SENDER_PROFILE
            else v
            for v in found
        ]
        return sorted(shown, key=lambda v: (v.replaced_at, v.id), reverse=True)

    def restore_profile_version(self, version_id: str) -> ProfileVersion:
        """Put an earlier version back. What is there now is kept as a version first, so a
        restore can itself be undone."""
        with self._uow(self._workspace_id) as uow:
            every = [
                *uow.own_workspace.versions(ProfileVersionKind.SENDER_PROFILE),
                *uow.own_workspace.versions(ProfileVersionKind.CAMPAIGN),
            ]
            match = next((v for v in every if v.id == version_id), None)
            if match is None:
                raise SettingsError("that earlier version no longer exists")
            if match.kind is ProfileVersionKind.SENDER_PROFILE:
                uow.own_workspace.set_sender_profile(match.data)
            else:
                if match.campaign_id is None:  # a campaign's versions go with it (cascade)
                    raise SettingsError("that earlier version no longer exists")
                uow.campaigns.update(
                    match.campaign_id,
                    {k: v for k, v in match.data.items() if k in CAMPAIGN_PROFILE_FIELDS},
                )
                uow.candidates.discard_stale(match.campaign_id)
            self._record_change(uow, "profile_version_restored", {"kind": match.kind.value})
            uow.commit()
        return match

    def kind(self) -> WorkspaceKind | None:
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            return workspace.kind if workspace else None

    def is_job_seeker(self) -> bool:
        with self._uow(self._workspace_id) as uow:
            return is_job_seeker(uow)

    def update_sender_profile(self, changes: dict[str, Any]) -> dict[str, Any]:
        """Merge ``changes`` into the profile and record that the operator has reviewed it.

        Every save is a review: the screen and the command line both ask the operator to
        confirm that each statement is true. ``reviewed_at`` is ours to set, never the client's.
        """
        changes = {k: v for k, v in changes.items() if k != REVIEWED_KEY}
        with self._uow(self._workspace_id) as uow:
            workspace = self._workspace(uow)
            seeker = workspace.kind is WorkspaceKind.JOB_SEEKER
            unknown = set(changes) - (SENDER_FIELDS | SEEKER_FIELDS if seeker else SENDER_FIELDS)
            if unknown:
                raise SettingsError(f"unknown sender profile field(s): {sorted(unknown)}")
            if "timezone" in changes:
                changes = {**changes, "timezone": canonical_zone(changes["timezone"])}
                if not valid_timezone(changes["timezone"]):
                    raise SettingsError(TIMEZONE_REFUSED)
            if isinstance(changes.get("overlap_hours"), str):
                changes = {**changes, "overlap_hours": canonical_overlap(changes["overlap_hours"])}
            if "privacy_url" in changes:
                if seeker:
                    raise SettingsError("a job seeker's profile has no privacy policy link")
                if not valid_privacy_url(changes["privacy_url"]):
                    raise SettingsError("the privacy policy link must be an https address")
            if seeker and not enough_sources(uow.candidate_sources.all()):
                raise SettingsError(NEEDS_SOURCES)
            try:
                if PRIVATE_TERMS in changes:
                    changes[PRIVATE_TERMS] = private_terms(changes[PRIVATE_TERMS])
                if AVOID_COMPANIES in changes:
                    changes[AVOID_COMPANIES] = avoid_companies(changes[AVOID_COMPANIES])
            except ListRefused as refused:
                raise SettingsError(str(refused)) from None
            before = shown_profile(workspace.sender_profile)
            if reopen_mode(workspace.settings) == KEEP:
                # A repeated setup that keeps what is saved: a blank answer never wipes a field.
                changes = keep_filled(dict(workspace.sender_profile), changes)
            edited = any(before.get(k) != v for k, v in changes.items())
            merged = {
                **workspace.sender_profile,
                **changes,
                REVIEWED_KEY: datetime.now(UTC).isoformat(),
            }
            if seeker:
                merged = with_track(merged, uow.candidate_sources.resume_text())
            if AVOID_COMPANIES in changes:
                merged[AVOID_COMPANIES] = self._apply_avoided(
                    uow, workspace.sender_profile.get(AVOID_COMPANIES, []), changes[AVOID_COMPANIES]
                )
            uow.own_workspace.set_sender_profile(merged)
            self._record_change(uow, "sender_profile_reviewed", {"fields": sorted(changes)})
            if edited:
                # Companies waiting to be added were judged for the sender as it was.
                uow.candidates.discard_stale()
            uow.commit()
        return shown_profile(merged)

    def _apply_avoided(
        self, uow: UnitOfWork, before: list[dict[str, Any]], after: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Bring the do-not-contact list in line with the ticked companies, and mark on each
        whether this list made its entry. Only those are ever taken off again: an entry the
        person (or an opt-out) made stays."""
        ours = {row["domain"] for row in before if row.get(OURS)}
        wanted = {row["domain"] for row in after if row["avoid"]}
        for domain in sorted(ours - wanted):
            uow.suppressions.remove_manual(SuppressionKind.DOMAIN, domain, actor=self._actor)
        stored = []
        for row in after:
            made = False
            if row["avoid"]:
                added = uow.suppressions.add(
                    SuppressionKind.DOMAIN,
                    row["domain"],
                    SuppressionReason.MANUAL,
                    actor=self._actor,
                )
                made = added or row["domain"] in ours
            stored.append({**row, OURS: made})
        return stored

    def update_seeker_preferences(self, changes: dict[str, Any]) -> dict[str, Any]:
        """Save what a job seeker typed on the search step: roles, notice, overlap, where.

        These are the person's own words, not a draft to confirm, so ``reviewed_at`` is neither
        set nor cleared, and the two-of-four sources rule does not apply.
        """
        unknown = set(changes) - SEEKER_PREFERENCE_FIELDS
        if unknown:
            raise SettingsError(f"unknown search preference(s): {sorted(unknown)}")
        roles = changes.get("roles_sought")
        if roles is not None and (
            not isinstance(roles, list)
            or len(roles) > 10
            or any(not isinstance(r, str) or len(r) > 120 for r in roles)
        ):
            raise SettingsError("roles sought: up to 10 short roles")
        if "timezone" in changes:
            changes = {**changes, "timezone": canonical_zone(changes["timezone"])}
            if not valid_timezone(changes["timezone"]):
                raise SettingsError(TIMEZONE_REFUSED)
        if isinstance(changes.get("overlap_hours"), str):
            changes = {**changes, "overlap_hours": canonical_overlap(changes["overlap_hours"])}
        for key, limit in PREFERENCE_LIMITS.items():
            value = changes.get(key)
            if value is not None and (not isinstance(value, str) or len(value) > limit):
                raise SettingsError(f"{key} is too long")
        with self._uow(self._workspace_id) as uow:
            workspace = self._workspace(uow)
            if workspace.kind is not WorkspaceKind.JOB_SEEKER:
                raise SettingsError("Search preferences are only for a job-seeker workspace.")
            merged = with_track(
                {**workspace.sender_profile, **changes}, uow.candidate_sources.resume_text()
            )
            if roles and not str(merged.get("mission") or "").strip():
                # "The work you want, in one sentence" is the roles the person just chose.
                merged["mission"] = "Looking for " + ", ".join(roles[:3]) + " roles."
            uow.own_workspace.set_sender_profile(merged)
            self._record_change(uow, "seeker_preferences_saved", {"fields": sorted(changes)})
            if any(workspace.sender_profile.get(k) != v for k, v in changes.items()):
                uow.candidates.discard_stale()
            uow.commit()
        return shown_profile(merged)

    def workspace_settings(self) -> dict[str, Any]:
        """The saved settings, and ``country_rules``: whether the rules apply now (read-only;
        the platform's staff may have them off whatever the workspace chose)."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            if workspace is None:
                return {}
            shown = {**workspace.settings, "country_rules": country_rules(uow).value}
            if workspace.kind is WorkspaceKind.JOB_SEEKER:
                shown["auto_approve_cold"] = False  # a note's page goes public only on approval
            return shown

    def update_workspace_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        if changes.get("send_enabled"):
            raise SettingsError("automatic sending cannot be switched on until Phase 5's gate")
        unknown = set(changes) - SETTING_FIELDS
        if unknown:
            raise SettingsError(f"cannot change setting(s): {sorted(unknown)}")
        with self._uow(self._workspace_id) as uow:
            workspace = self._workspace(uow)
            seeker = workspace.kind is WorkspaceKind.JOB_SEEKER
            if seeker and changes.get("auto_approve_cold"):
                raise SettingsError(
                    "Your notes always wait for you: each links a public page, and only your "
                    "approval publishes it."
                )
            merged = {**workspace.settings, **changes}
            low, high = merged.get("email_min_words", 50), merged.get("email_max_words", 90)
            if low > high:
                raise SettingsError(
                    say(
                        workspace.kind,
                        f"the shortest email ({low} words) cannot be longer than the longest"
                        f" ({high})",
                        f"the shortest note ({low} words) cannot be longer than the longest"
                        f" ({high})",
                    )
                )
            uow.own_workspace.set_settings(merged)
            self._record_change(uow, "settings_changed", changes)
            shown = {**merged, "country_rules": country_rules(uow).value}
            if seeker:
                shown["auto_approve_cold"] = False
            uow.commit()
        return shown

    @staticmethod
    def _workspace(uow: UnitOfWork) -> Workspace:
        workspace = uow.workspace()
        if workspace is None:
            raise NotFound(f"workspace {uow.workspace_id}")
        return workspace

    def _record_change(self, uow: UnitOfWork, kind: str, detail: dict[str, Any]) -> None:
        """Settings such as the safe-to-send safeguard and the budget are safety controls, so
        who changed them to what is part of the audit trail (the sender profile: only which
        fields, since it holds free text). Written in the same transaction as the change."""
        uow.events.append(EntityType.WORKSPACE, self._workspace_id, kind, self._actor, detail)

    # ------------------------------------------------------------------ campaigns

    def campaigns(self) -> list[Campaign]:
        with self._uow(self._workspace_id) as uow:
            return uow.campaigns.all()

    def campaigns_with_kind(self) -> tuple[list[Campaign], WorkspaceKind | None, Track, str]:
        """The campaigns, the workspace's kind (for the words they are shown in), a job
        seeker's track (for what is weak in their job titles) and the profile's stamp (to tell
        a brief drafted from an older profile), one read."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            if workspace is None:
                return uow.campaigns.all(), None, Track.ENGINEERING, profile_stamp({})
            profile = workspace.sender_profile
            return uow.campaigns.all(), workspace.kind, track_of(profile), profile_stamp(profile)

    def profile_stamp(self) -> str:
        """The stamp of the sender profile as it is now (what a brief is drafted from)."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
        return profile_stamp(workspace.sender_profile if workspace else {})

    def dismiss_brief_refresh(self, campaign_id: str) -> Campaign:
        """The person does not want the brief drafted again for the profile as it is now. Kept on
        the server; a later profile change suggests it again."""
        with self._uow(self._workspace_id) as uow:
            workspace = self._workspace(uow)
            updated = uow.campaigns.update(
                campaign_id, {"brief_refresh_dismissed": profile_stamp(workspace.sender_profile)}
            )
            uow.commit()
            return updated

    def track(self) -> Track:
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
        return track_of(workspace.sender_profile) if workspace else Track.ENGINEERING

    def create_campaign(self, name: str, target_titles: list[str], **fields: Any) -> Campaign:
        with self._uow(self._workspace_id) as uow:
            if not name.strip() or not target_titles:
                raise SettingsError(
                    say_in(
                        uow,
                        "a campaign needs a name and at least one wanted job title",
                        "a job search needs a name and at least one wanted job title",
                    )
                )
            if uow.campaigns.by_name(name.strip()):
                raise SettingsError(
                    say_in(
                        uow,
                        f"a campaign named {name.strip()!r} already exists",
                        f"a job search named {name.strip()!r} already exists",
                    )
                )
            created = uow.campaigns.create(name.strip(), target_titles, **fields)
            uow.commit()
            return created

    def update_campaign(self, campaign_id: str, changes: dict[str, Any]) -> Campaign:
        if changes.get("icp_brief") is not None:  # cleaned like a model's, so it is always usable
            changes = {**changes, "icp_brief": Brief.from_json(changes["icp_brief"]).to_json()}
        try:
            with self._uow(self._workspace_id) as uow:
                before = uow.campaigns.get(campaign_id)
                workspace = uow.workspace()
                if workspace is not None and reopen_mode(workspace.settings) == KEEP:
                    saved = {f: getattr(before, f) for f in CAMPAIGN_PROFILE_FIELDS}
                    changes = keep_filled(saved, changes)
                updated = uow.campaigns.update(campaign_id, changes)
                if updated.icp_brief != before.icp_brief:
                    uow.candidates.discard_stale(campaign_id)
                uow.commit()
                return updated
        except ValueError as error:
            raise SettingsError(str(error)) from None

    def activate_campaign(self, campaign_id: str) -> Campaign:
        """Switch a campaign on. The one that was active is paused: its leads wait."""
        with self._uow(self._workspace_id) as uow:
            before = uow.campaigns.active()
            activated = uow.campaigns.activate(campaign_id)
            self._record_change(
                uow,
                "campaign_activated",
                {"campaign": activated.name, "paused": before.name if before else None},
            )
            uow.commit()
            return activated

    def pause_campaign(self, campaign_id: str) -> Campaign:
        with self._uow(self._workspace_id) as uow:
            paused = uow.campaigns.pause(campaign_id)
            self._record_change(uow, "campaign_paused", {"campaign": paused.name})
            uow.commit()
            return paused

    def regenerate_brief(
        self, campaign_id: str, own: Mapping[str, Sequence[str]] | None = None
    ) -> Campaign:
        """Draft the campaign's brief again from its description and the sender profile. The
        model is asked outside any transaction; the brief replaces the one stored."""
        with self._uow(self._workspace_id) as uow:
            campaign = uow.campaigns.get(campaign_id)
            workspace = self._workspace(uow)
            profile = dict(workspace.sender_profile)
            kind = workspace.kind
        drafted = draft(self._llm, campaign=campaign, profile=profile, kind=kind, own=own)
        with self._uow(self._workspace_id) as uow:
            # the size classes a person chose are theirs: a redraft keeps them
            current = uow.campaigns.get(campaign_id)
            old = Brief.from_json(current.icp_brief)
            brief = replace(
                drafted.brief,
                size_classes=old.size_classes or drafted.brief.size_classes,
                remote=old.remote,
            )
            changes: dict[str, Any] = {
                "icp_brief": brief.to_json(),
                "brief_profile_stamp": profile_stamp(profile),
                "brief_refresh_dismissed": None,
            }
            # The starting campaign is still called "default": name it from the profile.
            name = defaults.campaign_name(current.name, kind, profile, current.target_titles)
            if name and uow.campaigns.by_name(name) is None:
                changes["name"] = name
            updated = uow.campaigns.update(campaign_id, changes)
            uow.candidates.discard_stale(campaign_id)
            self._record_change(
                uow,
                "campaign_brief_drafted",
                {"campaign_id": campaign_id, "fell_back": drafted.fell_back},
            )
            uow.commit()
            return updated

    # ------------------------------------------------------------------ rule-outs from a lead

    def add_rule_out(self, company_id: str, reason: str) -> RuleOut:
        """Add a person's reason to the brief of the lead's campaign, so that later screening and
        qualification rule such companies out. The lead itself is not changed."""
        text = rule_out_text(reason)
        return self._change_rule_outs(company_id, text, with_rule_out, "campaign_rule_out_added")

    def remove_rule_out(self, company_id: str, text: str) -> RuleOut:
        """Take a rule-out away again (the undo of ``add_rule_out``)."""
        return self._change_rule_outs(
            company_id, " ".join(text.split()), without_rule_out, "campaign_rule_out_removed"
        )

    def _change_rule_outs(
        self, company_id: str, text: str, change: Callable[[Brief, str], Brief], event: str
    ) -> RuleOut:
        with self._uow(self._workspace_id) as uow:
            company = uow.companies.get(company_id)  # NotFound for another workspace's lead
            if company.campaign_id is None:
                raise RuleOutRefused(
                    "rule_out_no_campaign",
                    say_in(
                        uow,
                        "This lead belongs to no campaign, so there is no brief to add it to.",
                        "This company belongs to no job search, so there is no brief to add it to.",
                    ),
                )
            brief = Brief.from_json(uow.campaigns.get(company.campaign_id).icp_brief)
            if brief.is_empty:
                # A brief holding only a rule-out would replace the description as what
                # companies are judged against.
                raise RuleOutRefused(
                    "rule_out_no_brief",
                    say_in(
                        uow,
                        "This campaign has no brief yet: draft it on the Campaigns page first.",
                        "This job search has no brief yet: draft it first.",
                    ),
                )
            changed = change(brief, text)
            uow.campaigns.update(company.campaign_id, {"icp_brief": changed.to_json()})
            uow.candidates.discard_stale(company.campaign_id)  # judged against the old brief
            # The words are not copied into the history: they may name someone.
            self._record_change(
                uow, event, {"campaign_id": company.campaign_id, "company_id": company_id}
            )
            uow.commit()
        return RuleOut(company.campaign_id, text, changed.disqualifiers)

    # ------------------------------------------------------------------ country policies

    def policies(self) -> list[CountryPolicy]:
        with self._uow(self._workspace_id) as uow:
            return uow.policies.all()

    def save_policy(
        self,
        country_code: str,
        rule: PolicyRule,
        *,
        requires_corporate_subscriber: bool = False,
        allowed_provenance: list[Provenance] | None = None,
        footer_template: str | None = None,
        reviewer: str | None = None,
    ) -> CountryPolicy:
        if len(country_code.strip()) != 2:
            raise SettingsError("a country is its two-letter ISO code, for example GB")
        policy = CountryPolicy(
            country_code=country_code.strip().upper(),
            rule=rule,
            requires_corporate_subscriber=requires_corporate_subscriber,
            allowed_provenance=tuple(allowed_provenance)
            if allowed_provenance is not None
            else None,
            footer_template=footer_template,
        )
        with self._uow(self._workspace_id) as uow:
            saved = uow.policies.upsert(policy, reviewer=reviewer)
            # Country rules decide who may be written to, so every change is in the audit trail.
            uow.events.append(
                EntityType.WORKSPACE,
                self._workspace_id,
                "policy_changed",
                self._actor,
                {
                    "country_code": saved.country_code,
                    "rule": saved.rule.value,
                    "requires_corporate_subscriber": saved.requires_corporate_subscriber,
                    "allowed_provenance": [p.value for p in saved.allowed_provenance or ()],
                    "version": saved.version,
                    "reviewed_by": saved.reviewed_by,
                },
            )
            uow.commit()
            return saved

    def delete_policy(self, country_code: str) -> None:
        """Remove a country's rule. Its leads are then held for you (no rule means no guess)."""
        code = country_code.strip().upper()
        with self._uow(self._workspace_id) as uow:
            if not uow.policies.delete(code):
                raise NotFound(f"no rule for {code}")
            uow.events.append(
                EntityType.WORKSPACE,
                self._workspace_id,
                "policy_deleted",
                self._actor,
                {"country_code": code},
            )
            uow.commit()

    # ------------------------------------------------------------------ suppressions

    def suppressions(self) -> list[SuppressionEntry]:
        with self._uow(self._workspace_id) as uow:
            return [
                SuppressionEntry(r.kind, r.reason, r.value_hash[:10], r.created_at)
                for r in uow.suppressions.entries()
            ]

    def suppress(
        self,
        kind: SuppressionKind,
        value: str,
        reason: SuppressionReason,
        *,
        actor: str | None = None,
    ) -> bool:
        """Add a value to the do-not-contact list. It is hashed here and never stored."""
        actor = actor or self._actor
        if not value.strip():
            raise SettingsError(
                say(
                    self.kind(),
                    "give the address or domain to suppress",
                    "give the address or domain to add to your do-not-contact list",
                )
            )
        with self._uow(self._workspace_id) as uow:
            added = uow.suppressions.add(kind, value, reason, actor=actor)
            if kind is SuppressionKind.DOMAIN:
                keep_avoided_entry(uow, value)
            uow.commit()
            return added

    # ------------------------------------------------------------------ mailboxes

    def dns_check(self, mailbox_id: str) -> dict[str, object]:
        with self._uow(self._workspace_id) as uow:
            mailbox = uow.mailboxes.get(mailbox_id)
        given = (mailbox.connection or {}).get("dkim_selector")  # one the person entered
        report = check_domain(
            mailbox.sending_domain,
            self._dns,
            [*([given] if given else []), *COMMON_DKIM_SELECTORS],
            mx_lookup=self._mx,
            gateway=mailbox.gateway.value,
        ).to_json()
        with self._uow(self._workspace_id) as uow:
            uow.mailboxes.set_dns_check(mailbox_id, report)
            uow.commit()
        return report
