# 0041 · A person's plan for each lead, saved from the web app or a chat app

- **Status:** accepted, 2026-12-02 (extends point 4 of [0038](0038-mcp-server-for-workspace-admins.md), as [0040](0040-chat-apps-may-edit-profile-and-campaigns.md) did)
- **Context:** going through hot leads in a chat (the triage, `outbound_triage_hot_leads`), a person decides "approve this one", "skip that one until March", "LinkedIn for this one". Outbound kept none of it: the decisions lived only in that conversation, a new chat started again, and the web app never saw them.
- **Decision:**
  1. **One plan per lead, in its own table** (`lead_plans`, migration 0039): a choice (approve, linkedin, add_person, retry, wait, skip; `domain.enums.PlanChoice`), a note of up to 500 characters, an optional date it holds until, who set it and when. Its own table, not columns on `companies`, so saving a plan never bumps the lead's `row_version` while the engine works on it (rule 5's short version-checked writes stay undisturbed).
  2. **It is a note, not a command.** The engine never reads it; setting it sends nothing, spends nothing and changes no status. A plan to skip, or to wait until a date still to come, only changes what the triage suggests for that lead.
  3. **Set from the lead page or a chat app.** `PUT /api/companies/{id}/plan` (`Permission.LEADS_WRITE`) and the action `outbound_set_lead_plan` (the seventh, `tools_write.PERMISSIONS`), which the model offers when the person decides something; it says what it will save and gets a yes, like the other actions. Read-only connections and members are refused as for every action. Every change is an `events` row (`lead_plan_set`, `lead_plan_cleared`).
  4. **Shown wherever the lead is:** the lead's detail and every leads-list row (`plan`), the chat answers (`your_plan`) and the triage.
  5. **Deleted with the lead and with the workspace** (`ErasureRepository.delete_company`, `_PURGED`).
- **Consequences:**
  - **Good:** a decision made in one chat is there in the next, on the lead page and for the team; the triage respects "skip" and "wait until".
  - **Bad:** a plan can go stale (the lead moves on and the plan still says "retry"); it is shown with its date and anyone can change or clear it.
- **Alternatives rejected:** columns on `companies` (version churn under the engine); free-text notes (the existing `notes` are what came with a target, and a choice is what the triage can act on); letting a plan pause the engine for a lead (a plan is advice; stopping contact is the do-not-contact list or rejecting the email).
- **Evidence:** `outbound/db/repositories/plans_lead.py`, `outbound/services/leads.py::LeadService.set_plan`, `outbound/api/routers/leads.py::set_plan`, `outbound/api/mcp/tools_write.py::set_lead_plan`, `outbound/api/mcp/present.py::triage_row`; tests in `tests/db/test_lead_plans.py`, `tests/api/test_lead_plans.py`, `tests/api/test_mcp_presentation.py`.
