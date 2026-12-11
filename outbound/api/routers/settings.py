from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends
from fastapi.responses import JSONResponse

from outbound.api.deps import Services, record_activity, record_audit, require, services
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    BriefOwnAnswersIn,
    CampaignIn,
    CampaignOut,
    CampaignPatch,
    PolicyIn,
    PolicyOut,
    ProfileVersionOut,
    SeekerPreferencesIn,
    SenderProfileIn,
    SuppressionIn,
    SuppressionOut,
    WorkspaceSettingsIn,
)
from outbound.domain import activity as act
from outbound.domain.audit import change
from outbound.domain.brief import Brief, contradictions
from outbound.domain.brief import gaps as brief_gaps
from outbound.domain.entities import Campaign
from outbound.domain.enums import ActivityCategory, Track, WorkspaceKind
from outbound.domain.permissions import Permission as P
from outbound.domain.profile_lists import brief_profile_changed
from outbound.domain.ranking import is_hiring_role, is_role
from outbound.domain.words import say
from outbound.services.settings import profile_template

router = APIRouter(prefix="/api/settings", tags=["settings"])


def campaign_warnings(
    icp_brief: object,
    target_titles: list[str],
    kind: WorkspaceKind | None = None,
    track: Track = Track.ENGINEERING,
) -> tuple[list[str], list[str]]:
    """What is weak in a campaign: gaps and contradictions in its brief, and wanted job titles
    that are not jobs or that find recruiting staff. Also used to preview a change."""
    brief = Brief.from_json(icp_brief)
    gaps = [*brief_gaps(brief, kind), *contradictions(brief, target_titles, kind)]
    titles: list[str] = []
    for t in target_titles:
        if not is_role(t, track):
            titles.append(
                f'"{t}" is not a job title, so a search for it finds nobody: use a role such '
                'as "Head of Operations".'
            )
        elif is_hiring_role(t) and track is not Track.CORPORATE:  # HR does hire there
            titles.append(
                say(
                    kind,
                    f'"{t}" finds recruiters, talent or HR staff: they rarely buy, and the '
                    "emails and LinkedIn messages would go to them. Use the role that decides "
                    "instead.",
                    f'"{t}" finds recruiters, talent or HR staff: they rarely decide who is hired '
                    "for the work, and your notes and LinkedIn messages would go to them. Use "
                    "the role that decides instead.",
                )
            )
    return gaps, titles


def _campaign(
    campaign: Campaign,
    kind: WorkspaceKind | None = None,
    track: Track = Track.ENGINEERING,
    stamp: str | None = None,
) -> CampaignOut:
    """The campaign with what is weak in it: gaps in its brief, entries in its job titles
    that are not job titles or that find recruiting staff."""
    out = CampaignOut.model_validate(campaign)
    out.brief_gaps, out.title_warnings = campaign_warnings(
        campaign.icp_brief, list(campaign.target_titles), kind, track
    )
    out.brief_profile_changed = brief_profile_changed(
        campaign.brief_profile_stamp, campaign.brief_refresh_dismissed, stamp
    )
    return out


def _track(svc: Services, kind: WorkspaceKind | None) -> Track:
    return svc.settings.track() if kind is WorkspaceKind.JOB_SEEKER else Track.ENGINEERING


def _shown(svc: Services, campaign: Campaign) -> CampaignOut:
    kind = svc.leads.workspace_kind()
    return _campaign(campaign, kind, _track(svc, kind), svc.settings.profile_stamp())


@router.get("/sender-profile", dependencies=[Depends(require(P.SETTINGS_READ))])
def sender_profile(svc: Annotated[Services, Depends(services)]) -> dict[str, Any]:
    return svc.settings.sender_profile()


@router.get("/sender-profile/template", dependencies=[Depends(require(P.SETTINGS_READ))])
def sender_profile_template(
    svc: Annotated[Services, Depends(services)], current: bool = False
) -> JSONResponse:
    """A file with every key of the sender profile: empty, or with today's values to edit.
    Upload it back with PUT /sender-profile."""
    body = profile_template(
        svc.settings.sender_profile() if current else None,
        job_seeker=svc.settings.is_job_seeker(),
    )
    name = "sender-profile.json" if current else "sender-profile-template.json"
    return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.put("/sender-profile", dependencies=[Depends(require(P.PROFILE_WRITE))])
def update_sender_profile(
    body: SenderProfileIn, svc: Annotated[Services, Depends(services)]
) -> dict[str, Any]:
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    saved = svc.settings.update_sender_profile(changes)
    record_activity(
        svc, act.SENDER_PROFILE_SAVED, ActivityCategory.ONBOARDING, fields_count=len(changes)
    )
    return saved


@router.get(
    "/profile-versions",
    response_model=list[ProfileVersionOut],
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def profile_versions(svc: Annotated[Services, Depends(services)]) -> list[ProfileVersionOut]:
    """Earlier versions of the sender profile and of each campaign's who-we-look-for part
    (what each save replaced), newest first."""
    return [
        ProfileVersionOut.model_validate(v, from_attributes=True)
        for v in svc.settings.profile_versions()
    ]


@router.post(
    "/profile-versions/{version_id}/restore",
    response_model=ProfileVersionOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def restore_profile_version(
    version_id: str, svc: Annotated[Services, Depends(services)]
) -> ProfileVersionOut:
    """Put an earlier version back; what is there now is kept as a version first."""
    restored = ProfileVersionOut.model_validate(
        svc.settings.restore_profile_version(version_id), from_attributes=True
    )
    record_activity(svc, act.PROFILE_VERSION_RESTORED, ActivityCategory.ONBOARDING)
    return restored


@router.patch("/seeker-preferences", dependencies=[Depends(require(P.PROFILE_WRITE))])
def update_seeker_preferences(
    body: SeekerPreferencesIn, svc: Annotated[Services, Depends(services)]
) -> dict[str, Any]:
    """A job seeker's search wishes, saved without confirming the profile."""
    if not svc.settings.is_job_seeker():
        raise ApiError(409, "not_job_seeker", "This is only for a job-seeker workspace.")
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    saved = svc.settings.update_seeker_preferences(changes)
    record_activity(svc, act.SEEKER_PREFERENCES_SAVED, ActivityCategory.ONBOARDING)
    return saved


@router.get("/workspace", dependencies=[Depends(require(P.SETTINGS_READ))])
def workspace_settings(svc: Annotated[Services, Depends(services)]) -> dict[str, Any]:
    return svc.settings.workspace_settings()


@router.put("/workspace", dependencies=[Depends(require(P.SETTINGS_WRITE))])
def update_workspace_settings(
    body: WorkspaceSettingsIn, svc: Annotated[Services, Depends(services)]
) -> dict[str, Any]:
    changes = body.model_dump(exclude_unset=True)
    # Only the budget may be null (it means "no ceiling"); a null anywhere else means "unchanged".
    for name in (
        "safe_to_send_only",
        "few_shot_examples",
        "timezone",
        "country_policy_enabled",
        "footer_enabled",
        "email_min_words",
        "email_max_words",
        "auto_discovery",
        "auto_approve_cold",
        "guess_verified_addresses",
        "auto_discovery_per_day",
        "auto_discovery_review_limit",
    ):
        if changes.get(name, "") is None:
            changes.pop(name)
    before = svc.settings.workspace_settings()
    saved = svc.settings.update_workspace_settings(changes)
    fields = sorted(changes)
    record_activity(svc, act.WORKSPACE_SETTINGS_CHANGED, ActivityCategory.ACCOUNT, fields=fields)
    # Before and after for the audit page; only plain values (no lists, no text a person wrote).
    plain = (bool, int, float, type(None))
    record_audit(
        svc,
        "workspace_settings_changed",
        fields=fields,
        changes=[
            change(name, before.get(name), saved.get(name, value))
            for name, value in sorted(changes.items())
            if isinstance(value, plain) and isinstance(before.get(name), plain)
            and before.get(name) != saved.get(name, value)
        ],
    )  # fmt: skip
    return saved


@router.get(
    "/campaigns", response_model=list[CampaignOut], dependencies=[Depends(require(P.SETTINGS_READ))]
)
def campaigns(svc: Annotated[Services, Depends(services)]) -> list[CampaignOut]:
    found, kind, track, stamp = svc.settings.campaigns_with_kind()
    return [_campaign(c, kind, track, stamp) for c in found]


@router.post(
    "/campaigns",
    response_model=CampaignOut,
    status_code=201,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def create_campaign(body: CampaignIn, svc: Annotated[Services, Depends(services)]) -> CampaignOut:
    fields = body.model_dump(exclude={"name", "target_titles"})
    made = svc.settings.create_campaign(body.name, body.target_titles, **fields)
    record_activity(svc, act.CAMPAIGN_CREATED, ActivityCategory.DISCOVERY)
    return _shown(svc, made)


@router.patch(
    "/campaigns/{campaign_id}",
    response_model=CampaignOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def update_campaign(
    campaign_id: str, body: CampaignPatch, svc: Annotated[Services, Depends(services)]
) -> CampaignOut:
    changes = body.model_dump(exclude_unset=True)
    updated = svc.settings.update_campaign(campaign_id, changes)
    record_activity(svc, act.CAMPAIGN_UPDATED, ActivityCategory.DISCOVERY, fields=sorted(changes))
    return _shown(svc, updated)


@router.post(
    "/campaigns/{campaign_id}/activate",
    response_model=CampaignOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def activate_campaign(campaign_id: str, svc: Annotated[Services, Depends(services)]) -> CampaignOut:
    """Switch this campaign on; the active one is paused and its leads wait."""
    activated = svc.settings.activate_campaign(campaign_id)
    record_activity(svc, act.CAMPAIGN_ACTIVATED, ActivityCategory.DISCOVERY)
    return _shown(svc, activated)


@router.post(
    "/campaigns/{campaign_id}/pause",
    response_model=CampaignOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def pause_campaign(campaign_id: str, svc: Annotated[Services, Depends(services)]) -> CampaignOut:
    paused = svc.settings.pause_campaign(campaign_id)
    record_activity(svc, act.CAMPAIGN_PAUSED, ActivityCategory.DISCOVERY)
    return _shown(svc, paused)


@router.post(
    "/campaigns/{campaign_id}/brief/regenerate",
    response_model=CampaignOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def regenerate_campaign_brief(
    campaign_id: str,
    svc: Annotated[Services, Depends(services)],
    body: Annotated[BriefOwnAnswersIn | None, Body()] = None,
) -> CampaignOut:
    drafted = svc.settings.regenerate_brief(
        campaign_id, body.model_dump() if body is not None else None
    )
    record_activity(svc, act.CAMPAIGN_BRIEF_DRAFTED, ActivityCategory.DISCOVERY)
    return _shown(svc, drafted)


@router.post(
    "/campaigns/{campaign_id}/brief/dismiss-refresh",
    response_model=CampaignOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def dismiss_brief_refresh(
    campaign_id: str, svc: Annotated[Services, Depends(services)]
) -> CampaignOut:
    """Keep the brief as it is: stop suggesting a redraft for the profile as it is now."""
    return _shown(svc, svc.settings.dismiss_brief_refresh(campaign_id))


@router.get(
    "/policies", response_model=list[PolicyOut], dependencies=[Depends(require(P.SETTINGS_READ))]
)
def policies(svc: Annotated[Services, Depends(services)]) -> list[PolicyOut]:
    return [PolicyOut.model_validate(p) for p in svc.settings.policies()]


@router.put(
    "/policies/{country_code}",
    response_model=PolicyOut,
    dependencies=[Depends(require(P.COMPLIANCE_WRITE))],
)
def save_policy(
    country_code: str, body: PolicyIn, svc: Annotated[Services, Depends(services)]
) -> PolicyOut:
    saved = svc.settings.save_policy(
        country_code,
        body.rule,
        requires_corporate_subscriber=body.requires_corporate_subscriber,
        allowed_provenance=body.allowed_provenance,
        footer_template=body.footer_template,
        reviewer=body.reviewed_by,
    )
    record_activity(svc, act.COUNTRY_POLICY_SAVED, ActivityCategory.ACCOUNT)
    record_audit(svc, "country_policy_saved", target_type="country", target_id=country_code)
    return PolicyOut.model_validate(saved)


@router.delete(
    "/policies/{country_code}", status_code=204, dependencies=[Depends(require(P.COMPLIANCE_WRITE))]
)
def delete_policy(country_code: str, svc: Annotated[Services, Depends(services)]) -> None:
    svc.settings.delete_policy(country_code)
    record_activity(svc, act.COUNTRY_POLICY_REMOVED, ActivityCategory.ACCOUNT)
    record_audit(svc, "country_policy_removed", target_type="country", target_id=country_code)


@router.get(
    "/suppressions",
    response_model=list[SuppressionOut],
    dependencies=[Depends(require(P.SETTINGS_READ))],
)
def suppressions(svc: Annotated[Services, Depends(services)]) -> list[SuppressionOut]:
    return [SuppressionOut.model_validate(e) for e in svc.settings.suppressions()]


@router.post(
    "/suppressions", status_code=201, dependencies=[Depends(require(P.SUPPRESSIONS_WRITE))]
)
def suppress(body: SuppressionIn, svc: Annotated[Services, Depends(services)]) -> dict[str, bool]:
    added = svc.settings.suppress(body.kind, body.value, body.reason)
    record_activity(svc, act.SUPPRESSION_ADDED, ActivityCategory.ACCOUNT, kind=str(body.kind))
    record_audit(svc, "suppression_added", kind=str(body.kind))
    return {"added": added}


@router.post("/mailboxes/{mailbox_id}/dns-check", dependencies=[Depends(require(P.MAILBOXES_OWN))])
def dns_check(mailbox_id: str, svc: Annotated[Services, Depends(services)]) -> dict[str, object]:
    checked = svc.settings.dns_check(mailbox_id)
    record_activity(svc, act.DNS_CHECKED, ActivityCategory.INTEGRATIONS)
    return checked
