"""The MCP server's actions: add target companies, retry a failed lead, mark a LinkedIn
message sent, and edit what the engine writes from (the sender profile and campaigns).

They were chosen because none of them can put an email in front of anyone: approving and
sending stay in the web app. Editing the profile or a campaign changes only drafts written from
then on, never one already in Review. Each calls the same route function or service as its web
route, so the same checks apply (validation, state machines, credits, read-only access after an
access date). Each answer carries a link to the page where the result shows. The edits take
``check_only`` to show the changes, field by field, before anything is saved.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Annotated, Any, Literal
from urllib.parse import quote

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, model_validator

from outbound.api.mcp import present
from outbound.api.mcp.access import Access, dump, tool
from outbound.api.mcp.tools_read import (
    CompanyId,
    CompanyName,
    OptionalCompanyId,
    WorkspaceArg,
    find_lead,
)
from outbound.api.routers import leads as lead_routes
from outbound.api.routers import linkedin as linkedin_routes
from outbound.api.routers import settings as settings_routes
from outbound.api.routers.targets import intake_out
from outbound.api.schemas import CampaignIn, CampaignPatch, SenderProfileIn
from outbound.domain.brief import Brief
from outbound.domain.company_size import SizeClass
from outbound.domain.enums import ImportSource, PlanChoice
from outbound.domain.permissions import Permission
from outbound.domain.permissions import Permission as P
from outbound.domain.profile_lists import without_sensitive

PERMISSIONS: dict[str, Permission | None] = {
    "add_targets": P.LEADS_WRITE,
    "retry_lead": P.LEADS_WRITE,
    "mark_linkedin_sent": P.LEADS_WRITE,
    "set_lead_plan": P.LEADS_WRITE,
    "update_sender_profile": P.PROFILE_WRITE,
    "update_campaign": P.CAMPAIGNS_WRITE,
    "create_campaign": P.CAMPAIGNS_WRITE,
}

MAX_TARGETS = 20  # per call; a longer list goes through Targets → Upload in the web app

# None of them deletes anything; adding and retrying reach the web (searches and vendors).
SPENDS = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True
)
RECORDS = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)
# Saving the same change twice leaves the same result.
EDITS = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)


class NewTarget(BaseModel):
    """One company to add. Give its website if you know it; otherwise its name and country."""

    company: Annotated[str | None, Field(max_length=200, description="The company's name.")] = None
    website: Annotated[
        str | None, Field(max_length=300, description="Its website or domain, e.g. acme.com.")
    ] = None
    person: Annotated[
        str | None, Field(max_length=200, description="A person to write to, if known.")
    ] = None
    title: Annotated[str | None, Field(max_length=200, description="That person's job.")] = None
    linkedin: Annotated[
        str | None, Field(max_length=300, description="That person's LinkedIn profile URL.")
    ] = None
    country: Annotated[
        str | None,
        Field(max_length=60, description="Country name or two-letter code, e.g. UK."),
    ] = None
    notes: Annotated[
        str | None, Field(max_length=2000, description="Anything the writer should know.")
    ] = None
    priority: Annotated[
        int | None, Field(ge=1, le=9, description="1 is worked first; default 5.")
    ] = None


REPLACES = " The whole new list: it replaces the old one (read it first to add to it)."


class Changes(BaseModel):
    """Changes by field name. A name it does not know is refused, never silently dropped."""

    @model_validator(mode="before")
    @classmethod
    def _known(cls, data: Any) -> Any:
        if isinstance(data, dict):
            unknown = sorted(set(data) - set(cls.model_fields))
            if unknown:
                raise ValueError(
                    f"unknown field(s): {', '.join(unknown)}. "
                    f"Allowed: {', '.join(cls.model_fields)}."
                )
        return data


class ProfileChanges(Changes):
    """The sender profile fields to change; leave out the ones that stay. The engine writes
    every email from this profile."""

    company_name: Annotated[
        str | None, Field(max_length=200, description="Your company's name, as emails say it.")
    ] = None
    domain: Annotated[str | None, Field(max_length=200, description="Your website.")] = None
    industry: Annotated[
        str | None, Field(max_length=200, description="What field you work in.")
    ] = None
    mission: Annotated[
        str | None,
        Field(max_length=1000, description="What you do and for whom, in a sentence or two; "
              "the writer uses it to say why you are writing."),
    ] = None  # fmt: skip
    geographic_focus: Annotated[
        str | None, Field(max_length=500, description="Where you work or sell.")
    ] = None
    signature_name: Annotated[
        str | None, Field(max_length=200, description="The name emails are signed with.")
    ] = None
    signature_title: Annotated[
        str | None, Field(max_length=200, description="The job under the signature.")
    ] = None
    legal_name: Annotated[
        str | None,
        Field(max_length=300, description="The legal name shown in the footer the law needs."),
    ] = None
    postal_address: Annotated[
        str | None,
        Field(max_length=500, description="The postal address shown in the email footer."),
    ] = None
    registration_details: Annotated[
        str | None,
        Field(max_length=500, description="Company number and the like, for the footer."),
    ] = None
    contact_info: Annotated[
        str | None, Field(max_length=500, description="How people reach you, for the footer.")
    ] = None
    narrative: Annotated[
        str | None,
        Field(max_length=8000, description="The longer story of your company: what the writer "
              "draws on for substance. Only true statements."),
    ] = None  # fmt: skip
    value_propositions: Annotated[
        list[Annotated[str, Field(max_length=500)]] | None,
        Field(max_length=30, description="What you offer a customer, one per item; the writer "
              "picks the one that suits each lead." + REPLACES),
    ] = None  # fmt: skip
    technologies: Annotated[
        list[Annotated[str, Field(max_length=500)]] | None,
        Field(max_length=30, description="Technologies you work with." + REPLACES),
    ] = None
    target_verticals: Annotated[
        list[Annotated[str, Field(max_length=500)]] | None,
        Field(max_length=30, description="The industries you sell to." + REPLACES),
    ] = None
    case_studies: Annotated[
        list[Annotated[str, Field(max_length=500)]] | None,
        Field(max_length=30, description="Results for customers that emails may cite; only "
              "true ones." + REPLACES),
    ] = None  # fmt: skip
    size_served: Annotated[
        list[Annotated[str, Field(max_length=80)]] | None,
        Field(max_length=10, description="Sellers only: the company sizes you sell to, such as "
              "'50-500 staff'; it shapes the brief." + REPLACES),
    ] = None  # fmt: skip
    privacy_url: Annotated[
        str | None,
        Field(max_length=300, description="Sellers only: your privacy policy page (https)."),
    ] = None
    years: Annotated[
        int | None, Field(ge=0, le=60, description="Job seekers only: years of experience.")
    ] = None
    notice_period: Annotated[
        str | None, Field(max_length=200, description="Job seekers only: your notice period.")
    ] = None
    overlap_hours: Annotated[
        str | None,
        Field(max_length=200, description="Job seekers only: hours you can overlap with."),
    ] = None
    location: Annotated[
        str | None, Field(max_length=200, description="Job seekers only: where you live now.")
    ] = None
    timezone: Annotated[
        str | None,
        Field(max_length=64, description="Job seekers only: your timezone, e.g. Asia/Kolkata."),
    ] = None
    roles_sought: Annotated[
        list[Annotated[str, Field(max_length=120)]] | None,
        Field(max_length=10, description="Job seekers only: the roles you look for." + REPLACES),
    ] = None
    greeting: Annotated[
        Literal["Hi", "Hello", "Dear"] | None, Field(description="How emails open.")
    ] = None
    outreach_goal: Annotated[
        str | None,
        Field(max_length=500, description="What an email asks for, e.g. a 15-minute call."),
    ] = None
    style_examples: Annotated[
        list[Annotated[str, Field(max_length=8000)]] | None,
        Field(max_length=6, description="Up to six emails you wrote, for voice and substance "
              "(never copied as a template)." + REPLACES),
    ] = None  # fmt: skip


class MustHave(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=300, description="The fact.")]
    weight: Annotated[int, Field(ge=1, le=3, description="How much it counts, 1 to 3.")] = 1


class BriefChanges(Changes):
    """The ideal-customer brief fields to change; leave out the ones that stay. Discovery
    searches by it, screens what it finds against it, and each lead's fit score is judged
    against it."""

    summary: Annotated[
        str | None,
        Field(max_length=1000, description="Who you look for, in a sentence or two: what a "
              "company is judged against."),
    ] = None  # fmt: skip
    company_type: Annotated[
        Literal["startup", "sme", "enterprise", "public_sector", "any"] | None,
        Field(description="The kind of company."),
    ] = None
    keywords: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None,
        Field(max_length=30, description="Words directories are searched by." + REPLACES),
    ] = None
    segments: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None,
        Field(max_length=30, description="Market segments." + REPLACES),
    ] = None
    regions: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None,
        Field(max_length=30, description="Countries or regions, e.g. UK." + REPLACES),
    ] = None
    size_range: Annotated[
        str | None, Field(max_length=200, description="Headcount, e.g. 10-200.")
    ] = None
    founded_after: Annotated[
        int | None, Field(ge=1900, le=2100, description="Only companies founded after.")
    ] = None
    funding_stages: Annotated[
        list[Annotated[str, Field(max_length=200)]] | None,
        Field(max_length=30, description="E.g. Seed, Series A." + REPLACES),
    ] = None
    industry_codes: Annotated[
        list[Annotated[str, Field(max_length=10)]] | None,
        Field(max_length=30, description="UK SIC codes, for the UK company register search."
              + REPLACES),
    ] = None  # fmt: skip
    must_haves: Annotated[
        list[MustHave] | None,
        Field(max_length=30, description="Facts a good customer must have; they make up most "
              "of the fit score." + REPLACES),
    ] = None  # fmt: skip
    disqualifiers: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None,
        Field(max_length=30, description="Rule-outs: a company that meets one scores 0."
              + REPLACES),
    ] = None  # fmt: skip
    buying_signals: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None,
        Field(max_length=30, description="Signs a company may buy now; they add to the score."
              + REPLACES),
    ] = None  # fmt: skip
    source_hints: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None,
        Field(max_length=30, description="Kinds of page that list such companies." + REPLACES),
    ] = None
    size_classes: Annotated[
        list[SizeClass] | None,
        Field(max_length=3, description="Job seekers only: company sizes wanted." + REPLACES),
    ] = None
    remote: Annotated[
        bool | None, Field(description="Job seekers only: whether remote roles are wanted.")
    ] = None
    seed_companies: Annotated[
        list[Annotated[str, Field(max_length=300)]] | None,
        Field(max_length=30, description="Examples of an ideal customer, for lookalike "
              "searches." + REPLACES),
    ] = None  # fmt: skip


CampaignName = Annotated[str | None, Field(max_length=200, description="The campaign's name.")]
TargetTitles = Annotated[
    list[Annotated[str, Field(min_length=1, max_length=200)]] | None,
    Field(max_length=30, description="Job titles to write to, e.g. Head of Operations; people "
          "are searched by them." + REPLACES),
]  # fmt: skip
IcpDescription = Annotated[
    str | None, Field(max_length=4000, description="Who the campaign is for, in your words.")
]
MinFit = Annotated[
    int | None,
    Field(ge=0, le=100, description="The lowest fit score a lead may have to be written to."),
]
Questions = Annotated[
    list[Annotated[str, Field(max_length=300)]] | None,
    Field(max_length=3, description="Up to three questions research answers about each lead."
          + REPLACES),
]  # fmt: skip
Cadence = Annotated[
    list[Annotated[int, Field(ge=0, le=365)]] | None,
    Field(max_length=6, description="Days after the first email that each email goes, e.g. "
          "[0, 3, 8]." + REPLACES),
]  # fmt: skip
CheckOnly = Annotated[
    bool,
    Field(description="Only show what would change, field by field; nothing is saved."),
]


# The web app's names for the fields a preview lists.
LABELS = {
    "company_name": "Company name", "domain": "Website", "industry": "Industry",
    "mission": "Mission", "geographic_focus": "Geographic focus",
    "signature_name": "Signature name", "signature_title": "Signature title",
    "legal_name": "Legal name", "postal_address": "Postal address",
    "registration_details": "Registration details", "contact_info": "Contact details",
    "narrative": "Story", "value_propositions": "Value propositions",
    "technologies": "Technologies", "target_verticals": "Target industries",
    "case_studies": "Case studies", "size_served": "Company size served",
    "greeting": "Greeting", "outreach_goal": "Outreach goal",
    "style_examples": "Style examples",
    "name": "Name", "target_titles": "Job titles", "icp_description": "Who it is for",
    "min_fit_score": "Minimum fit score", "research_questions": "Research questions",
    "cadence_days": "Follow-up days",
    "summary": "Summary", "company_type": "Company type", "keywords": "Keywords",
    "segments": "Segments", "regions": "Regions", "size_range": "Size",
    "founded_after": "Founded after", "funding_stages": "Funding stages",
    "industry_codes": "Industry codes (SIC)", "must_haves": "Must-haves",
    "disqualifiers": "Rule-outs", "buying_signals": "Buying signals",
    "source_hints": "Where such companies are listed", "seed_companies": "Example customers",
}  # fmt: skip
# The sender's own details: a preview says they change, never what they are.
PERSONAL = frozenset(
    {"contact_info", "phone", "email", "postal_address", "registration_details", "legal_name"}
)


def _changes(before: dict[str, Any], after: dict[str, Any], prefix: str = "") -> list[Any]:
    """The fields whose value differs, with the web app's name and the value before and after
    (the sender's own details only say that they change)."""
    found = []
    for key, value in after.items():
        if before.get(key) == value:
            continue
        label = LABELS.get(key, key.replace("_", " ").capitalize())
        row: dict[str, Any] = {
            "field": prefix + key,
            "label": f"Brief → {label}" if prefix == "brief." else label,
        }
        if key in PERSONAL:
            row["change"] = "changes (not shown here; see Settings → Profile)"
        else:
            row["before"], row["after"] = before.get(key), value
        found.append(row)
    return found


def _fit_impact(svc: Any, old: int | None, new: int) -> dict[str, Any] | None:
    """What a new minimum fit score means for the leads already scored between the two."""
    if old is None or old == new:
        return None
    low, high = sorted((old, new))

    def page(minimum: int) -> Any:
        return lead_routes.companies(
            svc, status=None, hold_reason=None, campaign_id=None, q=None,
            waiting_for_credits=None, min_fit=minimum, hot=None, source=None, country=None,
            bucket=None, sort="fit", direction="asc", include=None, limit=200, offset=0,
        )  # fmt: skip

    between = [c for c in page(low).items if c.fit_score is not None and c.fit_score < high]
    count = page(low).total - page(high).total
    names = [c.name or c.domain for c in between[:5]]
    return {
        "leads": count,
        "examples": names or None,
        "means": (
            f"{count} current lead{'' if count == 1 else 's'} score{'s' if count == 1 else ''} "
            f"from {low} to {high - 1}: "
            + (
                "they would now fall below the minimum."
                if new > old
                else "they would now reach the minimum."
            )
            + " Leads already past qualification keep their emails and messages; the new "
            "minimum applies to leads judged from now on."
        ),
    }


def _given(model: BaseModel | None) -> dict[str, Any]:
    return model.model_dump(exclude_none=True) if model else {}


def register(server: MCPServer, access: Access) -> None:
    @tool(server, SPENDS)
    def add_targets(
        targets: Annotated[
            list[NewTarget],
            Field(
                min_length=1,
                max_length=MAX_TARGETS,
                description="1 to 20 companies; give each "
                "a website if you know it, otherwise a name and a country.",
            ),
        ],
        workspace: WorkspaceArg = None,
        campaign_id: Annotated[
            str | None,
            Field(
                max_length=64,
                description="The campaign to add them to; default the active "
                "one. outbound_list_campaigns names them.",
            ),
        ] = None,
        check_only: Annotated[
            bool,
            Field(
                description="Only check the rows: nothing is saved, nothing is searched and "
                "no credit is spent."
            ),
        ] = False,
    ) -> dict[str, Any]:
        """Add up to 20 companies as leads, as Targets → Add does in the web app. Each row
        says whether it was added, was already a lead, needs a website to be confirmed, or was
        refused and why. The engine then researches each new lead and writes to it, which
        spends AI credits. Ask the person before adding; use check_only to try a list first."""
        with access.open("add_targets", workspace) as opened:
            rows = [t.model_dump(exclude_none=True) for t in targets]
            report = opened.svc.intake.run(
                rows, source=ImportSource.UI, campaign_id=campaign_id, validate_only=check_only
            )
            out = dump(intake_out(report))
            return {
                "checked_only": check_only or None,
                "rows": [
                    {**row, "web_url": opened.link(f"/leads?q={quote(row['website'])}")}
                    if row.get("result") == "Already a lead" and row.get("website")
                    else row
                    for row in present.intake_rows(out["rows"], check_only, rows)
                ],
                "web_url": opened.link("/leads"),
            }

    @tool(server, SPENDS)
    def retry_lead(company_id: CompanyId, workspace: WorkspaceArg = None) -> dict[str, Any]:
        """Send a failed lead back to the step that failed, now, instead of waiting for its
        automatic retry. Only a lead whose status is failed can be retried
        (outbound_search_leads with bucket=decision lists them). The retry spends AI credits
        again."""
        with access.open("retry_lead", workspace) as opened:
            lead = dump(lead_routes.retry(company_id, opened.svc))
            return {"lead": lead, "web_url": opened.link(f"/leads/{company_id}")}

    @tool(server, RECORDS)
    def mark_linkedin_sent(
        linkedin_id: Annotated[
            str,
            Field(
                min_length=1,
                max_length=64,
                description="The message's id: items[].item.id "
                "from outbound_list_linkedin_messages.",
            ),
        ],
        workspace: WorkspaceArg = None,
    ) -> dict[str, Any]:
        """Record that the person sent this LinkedIn message themselves (nothing is sent from
        Outbound). The lead's email, if one is not yet in the mailbox, then waits so the
        company is not contacted twice; `email_held` says whether that happened. The id comes
        from outbound_list_linkedin_messages."""
        with access.open("mark_linkedin_sent", workspace) as opened:
            result = dump(linkedin_routes.mark_sent(linkedin_id, opened.svc))
            return {**result, "web_url": opened.link("/linkedin?state=sent")}

    @tool(server, EDITS)
    def update_sender_profile(
        changes: Annotated[
            ProfileChanges,
            Field(description="Only the fields to change; the others stay as they are."),
        ],
        workspace: WorkspaceArg = None,
        check_only: CheckOnly = False,
    ) -> dict[str, Any]:
        """Change the sender profile, as Settings → Profile does: your company, what you
        offer, the signature, the footer details and the voice every email is written in.
        Only the fields given change. Say what you will change and get the person's yes first;
        use check_only to show the changes. A change affects emails written from now on, never
        one already in Review. Saving also records that the person reviewed the profile, so
        only save statements they confirm are true. outbound_get_sender_profile reads it."""
        with access.open("update_sender_profile", workspace) as opened:
            given = _given(changes)
            if not given:
                raise ToolError("Say what to change: give at least one field in `changes`.")
            before = without_sensitive(settings_routes.sender_profile(opened.svc))
            found = _changes(before, given)
            url = opened.link("/settings?tab=profile")
            if check_only or not found:
                return {"changes": found, "saved": False, "web_url": url}
            saved = settings_routes.update_sender_profile(SenderProfileIn(**given), opened.svc)
            return {
                "changes": found,
                "saved": True,
                "profile": without_sensitive(saved),
                "web_url": url,
            }

    def _campaign(opened: Any, campaign_id: str | None) -> dict[str, Any]:
        found = dump(settings_routes.campaigns(opened.svc))
        if campaign_id and campaign_id.strip():
            match = [c for c in found if c["id"] == campaign_id.strip()]
            if not match:
                raise ToolError(
                    "No campaign with that id in this workspace; outbound_list_campaigns "
                    "names them."
                )
            return match[0]  # type: ignore[no-any-return]
        active = [c for c in found if c["status"] == "active"]
        if not active:
            raise ToolError(
                "No campaign is active. Say which campaign in campaign_id "
                "(outbound_list_campaigns names them)."
            )
        return active[0]  # type: ignore[no-any-return]

    @tool(server, EDITS)
    def update_campaign(
        workspace: WorkspaceArg = None,
        campaign_id: Annotated[
            str | None,
            Field(
                max_length=64,
                description="The campaign to change; default the active one. "
                "outbound_list_campaigns names them.",
            ),
        ] = None,
        name: CampaignName = None,
        target_titles: TargetTitles = None,
        icp_description: IcpDescription = None,
        min_fit_score: MinFit = None,
        research_questions: Questions = None,
        cadence_days: Cadence = None,
        brief: Annotated[
            BriefChanges | None,
            Field(description="Changes to the ideal-customer brief; only the fields given change."),
        ] = None,
        check_only: CheckOnly = False,
    ) -> dict[str, Any]:
        """Change a campaign, as the Campaigns page does: its name, the job titles to write
        to, who it is for, the lowest fit score, research questions, the follow-up days, and
        its ideal-customer brief (summary, must-haves, rule-outs, buying signals, keywords...).
        Only the fields given change. Say what you will change and get the person's yes first;
        use check_only to show the changes. A change affects leads judged and emails written
        from now on, never an email already in Review; companies found but not yet added are
        judged again against a changed brief. The answer lists what is still weak in the brief
        (`brief_gaps`) and wanted titles that are not jobs (`title_warnings`). Making a
        campaign the active one, pausing it or redrafting its brief with AI is done in the web
        app."""
        with access.open("update_campaign", workspace) as opened:
            current = _campaign(opened, campaign_id)
            fields: dict[str, Any] = {
                "name": name, "target_titles": target_titles,
                "icp_description": icp_description, "min_fit_score": min_fit_score,
                "research_questions": research_questions, "cadence_days": cadence_days,
            }  # fmt: skip
            given = {k: v for k, v in fields.items() if v is not None}
            found = _changes(current, given)
            brief_given = _given(brief)
            if not given and not brief_given:
                raise ToolError("Say what to change: give at least one field or `brief`.")
            if brief_given:
                old = Brief.from_json(current.get("icp_brief")).to_json()
                new = Brief.from_json({**old, **brief_given}).to_json()
                found += _changes(old, {k: new.get(k) for k in brief_given}, "brief.")
                given["icp_brief"] = new
            url = opened.link("/campaigns")
            answer: dict[str, Any] = {"campaign_id": current["id"], "name": current["name"]}
            if min_fit_score is not None:
                impact = _fit_impact(opened.svc, current.get("min_fit_score"), min_fit_score)
                if impact:
                    answer["impact"] = impact
            if check_only or not found:
                gaps, titles = settings_routes.campaign_warnings(
                    given.get("icp_brief", current.get("icp_brief")),
                    list(given.get("target_titles", current.get("target_titles") or [])),
                    opened.svc.leads.workspace_kind(),
                    opened.svc.settings.track(),
                )
                return {
                    **answer, "changes": found, "saved": False,
                    "brief_gaps": gaps or None, "title_warnings": titles or None, "web_url": url,
                }  # fmt: skip
            saved = dump(
                settings_routes.update_campaign(current["id"], CampaignPatch(**given), opened.svc)
            )
            return {**answer, "changes": found, "saved": True, "campaign": saved, "web_url": url}

    @tool(server, RECORDS)
    def create_campaign(
        name: Annotated[str, Field(min_length=1, max_length=200, description="Its name.")],
        target_titles: Annotated[
            list[Annotated[str, Field(min_length=1, max_length=200)]],
            Field(
                min_length=1,
                max_length=30,
                description="Job titles to write to, e.g. "
                "Head of Operations; people are searched by them.",
            ),
        ],
        workspace: WorkspaceArg = None,
        icp_description: IcpDescription = None,
        min_fit_score: MinFit = None,
        research_questions: Questions = None,
        brief: Annotated[
            BriefChanges | None, Field(description="Its ideal-customer brief, if known.")
        ] = None,
        check_only: CheckOnly = False,
    ) -> dict[str, Any]:
        """Make a new campaign, as the Campaigns page does. When another campaign is active,
        the new one starts paused and nothing changes until the person switches to it in the
        web app; a workspace's first campaign is its active one. Say what you will create and
        get the person's yes first; check_only shows it without saving."""
        with access.open("create_campaign", workspace) as opened:
            existing = dump(settings_routes.campaigns(opened.svc))
            if any(c["name"].strip().lower() == name.strip().lower() for c in existing):
                raise ToolError(f"A campaign named “{name.strip()}” already exists.")
            active = next((c["name"] for c in existing if c["status"] == "active"), None)
            body = CampaignIn(
                name=name.strip(), target_titles=target_titles,
                icp_description=icp_description,
                min_fit_score=60 if min_fit_score is None else min_fit_score,
                research_questions=research_questions or [],
            )  # fmt: skip
            brief_json = Brief.from_json(_given(brief)).to_json() if brief else None
            starts = (
                f"paused: “{active}” stays the active campaign until you switch in the web app"
                if active
                else "active: it is the workspace's first campaign"
            )
            url = opened.link("/campaigns")
            if check_only:
                planned = {**body.model_dump(), "icp_brief": brief_json}
                gaps, titles = settings_routes.campaign_warnings(
                    brief_json,
                    list(target_titles),
                    opened.svc.leads.workspace_kind(),
                    opened.svc.settings.track(),
                )
                return {
                    "campaign": planned, "starts": starts, "saved": False,
                    "brief_gaps": gaps or None, "title_warnings": titles or None, "web_url": url,
                }  # fmt: skip
            made = settings_routes.create_campaign(body, opened.svc)
            if brief_json is not None:
                patch = CampaignPatch(icp_brief=brief_json)
                made = settings_routes.update_campaign(made.id, patch, opened.svc)
            return {"campaign": dump(made), "starts": starts, "saved": True, "web_url": url}


PLAN_WORDS = {c.value: c for c in PlanChoice}


def register_plans(server: MCPServer, access: Access) -> None:
    @tool(server, RECORDS)
    def set_lead_plan(
        choice: Annotated[
            str,
            Field(
                max_length=20,
                description="The person's next step: approve (its email), linkedin (send the "
                "message), add_person, retry, wait or skip; clear removes the plan.",
                json_schema_extra={"enum": [*PLAN_WORDS, "clear"]},
            ),
        ],
        company_id: OptionalCompanyId = None,
        company: CompanyName = None,
        note: Annotated[
            str, Field(max_length=500, description="Why, or what to remember: a line or two.")
        ] = "",
        until: Annotated[
            date | None,
            Field(description="A date it holds until (YYYY-MM-DD), e.g. skip until 2027-03-01."),
        ] = None,
        workspace: WorkspaceArg = None,
    ) -> dict[str, Any]:
        """Save the person's own next step for a lead, as they decide it in the chat ("skip
        Corvera until March", "approve Revyl after the call"), so it is there in later chats,
        in the triage and on the lead's page. It is a note for them and their team: nothing is
        sent, no credit is spent and the engine works the same. Say what you will save and get
        their yes first. Give `until` only when the person named a date; never invent one. A
        new plan replaces the lead's plan, whoever saved it; the answer says what it replaced.
        Find the lead by its id, name or website."""
        word = choice.strip().lower().replace(" ", "_")
        if word not in PLAN_WORDS and word != "clear":
            raise ToolError(
                f"“{choice}” is not a plan: use approve, linkedin, add_person, retry, wait, "
                "skip, or clear."
            )
        with access.open("set_lead_plan", workspace) as opened:
            company_id = find_lead(opened.svc, company_id, company)
            earlier = opened.svc.leads.plans([company_id]).get(company_id)
            when = datetime.combine(until, time(), tzinfo=UTC) if until else None
            plan = opened.svc.leads.set_plan(
                company_id, None if word == "clear" else PLAN_WORDS[word], note=note, until=when
            )
            shown = present.plan_text(
                {"choice": plan.choice.value, "note": plan.note,
                 "until": plan.until.isoformat() if plan.until else None}
                if plan else None
            )  # fmt: skip
            replaced = present.plan_text(
                {"choice": earlier.choice.value, "note": earlier.note,
                 "until": earlier.until.isoformat() if earlier.until else None}
                if earlier and plan is not None else None
            )  # fmt: skip
            return {
                "saved": True,
                "your_plan": shown,
                "replaced": replaced,
                "cleared": plan is None or None,
                "web_url": opened.link(f"/leads/{quote(company_id)}"),
            }
