"""The MCP server's three actions: add target companies, retry a failed lead, and mark a
LinkedIn message sent.

They were chosen because none of them can put an email in front of anyone: approving and
sending stay in the web app. Each calls the same service as its web route, so the same checks
apply (state machines, credits, read-only access after an access date). Each answer carries a
link to the page where the result shows.
"""

from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import quote

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from outbound.api.mcp import present
from outbound.api.mcp.access import Access, dump, tool
from outbound.api.mcp.tools_read import CompanyId, WorkspaceArg
from outbound.api.routers import leads as lead_routes
from outbound.api.routers import linkedin as linkedin_routes
from outbound.api.routers.targets import intake_out
from outbound.domain.enums import ImportSource
from outbound.domain.permissions import Permission
from outbound.domain.permissions import Permission as P

PERMISSIONS: dict[str, Permission | None] = {
    "add_targets": P.LEADS_WRITE,
    "retry_lead": P.LEADS_WRITE,
    "mark_linkedin_sent": P.LEADS_WRITE,
}

MAX_TARGETS = 20  # per call; a longer list goes through Targets → Upload in the web app

# None of them deletes anything; adding and retrying reach the web (searches and vendors).
SPENDS = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True
)
RECORDS = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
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
                    for row in present.intake_rows(out["rows"], check_only)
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
