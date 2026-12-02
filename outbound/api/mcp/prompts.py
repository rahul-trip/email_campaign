"""Ready-made requests a chat app offers as starters (MCP prompts: ``prompts/list``).

Claude shows them as slash commands or in the attach menu, other apps in their own way. Each is
a short, plain request that names the tools to use, so a person who has just connected has
something to tap instead of a blank chat box. They read; the one that edits (``update_my_pitch``)
shows the changes and waits for the person's yes before saving.
"""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

WorkspaceArg = Annotated[
    str | None,
    Field(description="The workspace's slug, if you have more than one; leave it empty if not."),
]


def _in(workspace: str | None) -> str:
    return f" in the workspace `{workspace.strip()}`" if workspace and workspace.strip() else ""


# The starters and what each asks for; ``tests/api/test_mcp.py`` checks they name real tools.
PROMPTS = (
    "daily_briefing",
    "whats_waiting",
    "why_did_this_lead_stop",
    "hot_leads",
    "linkedin_to_send",
    "weekly_report",
    "update_my_pitch",
)


def register(server: MCPServer) -> None:
    @server.prompt(
        title="Daily briefing",
        description="How Outbound is doing today and what needs you, in a few lines.",
    )
    def daily_briefing(workspace: WorkspaceArg = None) -> str:
        return (
            f"Give me my Outbound daily briefing{_in(workspace)}. Use outbound_get_briefing. "
            "Tell me in a few lines: how many emails wait for approval and the "
            "best ones, LinkedIn messages to send, leads that need a decision and why, whether "
            "the engine is running, and anything setup still needs. End with the one thing I "
            "should do first."
        )

    @server.prompt(
        title="What's waiting for me?",
        description="Emails to approve, LinkedIn messages to send and leads that need you.",
    )
    def whats_waiting(workspace: WorkspaceArg = None) -> str:
        return (
            f"What is waiting for me in Outbound{_in(workspace)}? Start with "
            "outbound_get_briefing: emails waiting for approval, LinkedIn messages to send and "
            "leads that need a decision, each with who it is and why; offer the full lists "
            "(outbound_list_review_queue, outbound_list_linkedin_messages) if there are more. "
            "Approving happens in the web app; give me the links."
        )

    @server.prompt(
        title="Why did this lead stop?",
        description="What happened to one company, step by step, and what to do about it.",
    )
    def why_did_this_lead_stop(
        company: Annotated[str, Field(description="The company's name or website.")],
        workspace: WorkspaceArg = None,
    ) -> str:
        return (
            f"Why did {company.strip()} stop in Outbound{_in(workspace)}? Read "
            "outbound_get_lead_activity with company set to it, and explain what "
            "happened step by step in plain words (the hold reason or failure kind, which "
            "vendors were tried for the email). Then say what I can do: retry it "
            "(outbound_retry_lead, ask me first), or what to change in the web app."
        )

    @server.prompt(
        title="My hottest leads",
        description="The leads that fit best right now, and why each fits.",
    )
    def hot_leads(workspace: WorkspaceArg = None) -> str:
        return (
            f"Go through my hottest leads in Outbound{_in(workspace)} with "
            "outbound_triage_hot_leads: say the counts per action first, then ten at a time, one "
            "line each (who, why it fits, the one thing to do and its link). Offer the next ten "
            "and the filter by action."
        )

    @server.prompt(
        title="LinkedIn messages to send",
        description="The LinkedIn notes ready to paste, best leads first.",
    )
    def linkedin_to_send(workspace: WorkspaceArg = None) -> str:
        return (
            f"Which LinkedIn messages are ready for me to send{_in(workspace)}? Use "
            "outbound_list_linkedin_messages (state drafted, sorted by fit). For each: the "
            "person, their company, the connection note, and their profile link. When I say I "
            "sent one, mark it with outbound_mark_linkedin_sent."
        )

    @server.prompt(
        title="Weekly report",
        description="What Outbound found, wrote and spent over a period, with what worked.",
    )
    def weekly_report(
        days: Annotated[str, Field(description="How many days to cover; 7 if empty.")] = "7",
        workspace: WorkspaceArg = None,
    ) -> str:
        period = days.strip() if days and days.strip().isdigit() else "7"
        return (
            f"Write my Outbound report for the last {period} days{_in(workspace)}. Use "
            f"outbound_get_report with kind funnel and cost (days={period}), daily, quality and "
            "sources, and outbound_get_usage. Cover: companies found and leads added, emails "
            "written and approved, how many were sent unedited, the sources that worked best, "
            "AI credits used and left. Keep it short, with the numbers."
        )

    @server.prompt(
        title="Update my pitch",
        description="Refresh what emails say about you: your offer, proof and signature.",
    )
    def update_my_pitch(
        change: Annotated[
            str, Field(description="What to change, in your words; empty to review it all.")
        ] = "",
        workspace: WorkspaceArg = None,
    ) -> str:
        wanted = f" I want this changed: {change.strip()}" if change and change.strip() else ""
        return (
            f"Help me update the sender profile Outbound writes my emails from{_in(workspace)}."
            f"{wanted} Read outbound_get_sender_profile and outbound_list_campaigns first, then "
            "suggest concrete edits (what we offer, case studies, the outreach goal, the "
            "signature) and point out anything vague or missing. Show the changes with "
            "outbound_update_sender_profile check_only=true, and save only after I say yes."
        )
