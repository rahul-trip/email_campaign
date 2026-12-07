# Screens needed to restore dropped features (2026-12-07)

From the four parity audits in this folder (`areas-01-05.md`, `areas-06-10.md`, `areas-11-16.md`, `areas-17-20.md`).
Each entry is a screen the existing Stitch designs (`../design-refs/`) do not cover. Controls that fit an existing
screen are listed separately at the bottom and need no new design.

All screens: desktop 1440 unless noted, light theme, existing palette and design system, invented data only.
CS = Customer Search (seller), JS = Job Search.

## A. New screens

1. **Get started (outside a workspace).** States on one board or as separate screens:
   choose a workspace (list of the person's workspaces with mode badge + "Create a workspace" + "Join with a code");
   create a workspace and pick its kind (two big choices: "I'm looking for a job" / "I sell to companies", the kind is
   permanent, say so); join with a code (code field, then a waiting state "Waiting for an admin to let you in");
   "Your workspace was deleted" with "Ask for a new workspace" and a sent state. Also a link "Admin console" for staff.
2. **Shell additions (CS):** workspace switcher dropdown open (workspaces with mode badges, "Create or join"),
   account menu open (name, email, Your account, Theme: Light/Dark/System, Admin console for staff, Sign out),
   notification bell open (panel: unread dot, grouped items "4 drafts ready", "Hot lead: Beta Grid", "Search finished:
   12 found, 4 fit", "Discovery paused while 50 drafts wait", "Run failed: a source didn't answer", each with time and link,
   "Mark all read"), and the ⌘K command palette open (search box; groups Pages, Accounts, Actions: "Add an account",
   "Start a search", "Switch theme"; keyboard hints).
3. **Banner states board:** one banner each, as on top of a page: read-only (access ended) with "See your plan";
   access ends in 5 days; platform announcement (staff text, dismissable); worker not running ("Searches are queued but
   nothing is picking them up. We're on it."); country rules off for this workspace (only when they matter); staff
   viewing: "Superadmin view of Fernhill Analytics — read-only" with Exit; engine stopped by you with "Start the engine";
   engine stopped by Outbound staff (no button, says who to ask). Engine chip variants: Running · next search 14:00,
   Search running, Waiting its turn, Stuck (needs attention), Stopped.
4. **Engine control on Searches (CS):** the Searches page top with an "Automatic work" card: state, "Stop the engine"
   (confirm dialog shown: "Stop the engine? Nothing new is found or written until you start it. Drafts you approve
   still save."), and the stopped variant with "Start the engine"; a run card in "Stuck" state with plain words.
5. **Lead detail, full (CS)** — extends design-refs 51 (job version) for a seller account, long page:
   header with Edit (name, country, priority, campaign) in a side drawer open; paused-campaign notice;
   **Research** section: What we learned (summary, products), In the news (dated items with source), Hiring and
   technology, Answers to your research questions (question → answer → source), Why now, Risks;
   score with criteria (existing) + "Override and qualify" for a screened-out lead (variant strip);
   **People** card with one person's "More" menu open: Edit person, Doesn't work here, Write to this person instead,
   Find LinkedIn / Remove LinkedIn, Record consent, Skip the address check / Check it again, Remove person;
   "Check who works here" and "Find more people by role";
   **Your plan** card (text + due date, "Plans due" chip); **LinkedIn messages** list (drafted/sent/skipped);
   **Shared directory** card (where the address came from, "Report a wrong detail", "Don't use the directory for this account");
   **Details** fold open: vendor and model calls table (step, what it asked, result, credits), "Your values kept"
   (your value vs the engine's), next automatic retry time; **Danger zone**: Do not contact this company,
   Delete this account (confirm).
6. **Lead detail, Job Search extras** (company page): Open roles card (role, place/remote, posted, link to the
   board, "Check again"), "More roles on Work at a Startup" link, **What came of it** outcome picker
   (No reply / Replied / Interview / Offer / Not a fit, with date), the proof page card (state: Live / Draft / Taken down,
   views count, "Edit page", "Take it down" / "Put it back up").
7. **Proof page editor (JS):** full-screen editor for one company's public page: left the parts list (noticed, what I'm
   looking for, projects, links, open roles, 90-day plan, the ask...) each editable and reorderable, claims your profile
   does not back flagged amber with the fix; right the live rendered preview (like design-refs/04); top bar:
   "Back to the engine's version", Preview, Save; states: unsaved changes, taken down.
8. **LinkedIn messages (CS):** master-detail: company queue left; right the person and the drafted message with ONE
   primary "Copy & open LinkedIn", secondary Rewrite, tertiary Mark as sent, Skip; Drafted / Sent switch; filters.
9. **What to do next (Triage) (CS):** "One next step for each hot account. Hot means a score above 75." Cards with
   score, reason, the one action, Skip with undo; filter pills by action with counts.
10. **Reports (CS):** period 7/30/90 days/1 year; tiles (approved this week, new accounts, sent without an edit,
    credits used, cache reuse); 14-day series chart; funnel found → added → drafted → approved; where good accounts
    come from; fit-score histogram with the minimum line and "N below your minimum"; why ruled out; writing quality;
    outcomes (JS variant row noted); vendor detail folded (staff only).
11. **Today additions:** CS: "What happened" activity feed, week figures strip, Plans due card, LinkedIn-ready strip,
    active campaign card with fit histogram. JS: calmer layout with the same pieces in job words.
12. **Needs you additions (CS):** held lead with "Resume at" chooser (Research / Contacts / Email / Writing),
    "Release all (n)" bulk bar, "Skip the country rule for this account" action, next automatic retry time on a row.
13. **Records filters (CS):** filter row with Hold, Plan, Outcome, Country added; Saved views menu open; per-account
    credits column.
14. **Settings › Your profile, Job Search:** sources section (several GitHub accounts, several websites, LinkedIn PDF,
    other documents, "Add all found" suggestions), "Draft my profile again", "Fill it with your own chat assistant"
    (copy prompt, paste result, preview changes).
15. **Setup check (both):** list of items with status (done / missing / worth a look) and one fix button each; reachable
    after setup.
16. **Campaign gate + templates (CS) / job-search gate (JS):** when no active campaign: "Create your campaign" with
    3-4 templates and "Start from my profile".
17. **Policies & privacy, country rules on (CS):** table of countries with rule, footer, reviewer, version;
    "Add a country" dialog open with incorporated-only and address-source settings; "Release leads the rules no longer hold".
18. **Jobs (JS):** list plus the YC "More roles on Work at a Startup" section, row states "No contact yet — apply on
    their page" / "Finding a contact", "Show more".
19. **Plan & credits (CS, member view and admin view):** allowances (people, mailboxes, active campaigns), credits,
    ask for more (members too), access end date.
20. **Onboarding welcome and finish (both modes):** welcome (what will happen, 5 steps) and "You're all set" with next steps.
21. **Guided tour:** one step shown (spotlight on the To approve menu item, "Step 2 of 6", Next / Skip tour).
22. **Not found** page (inside a workspace).
23. **Admin: Plans (read-only for platform admins) and AI models for platform admins** — one screen of the plans catalog
    in read-only state.

## B. No new design needed (add to existing screens)

Menu entries for LinkedIn, What to do next, Reports (sidebar + phone More); "Forgot password?" link on sign-in;
team member list read-only for members; members can add to Do not contact, pause a campaign, see Plan, ask for credits;
superadmin viewers can read Settings pages; outcome filter fix in `records/query.ts`; Brief editor shows `segments`
("Kinds of company") in both modes and `keywords` for JS (and onboarding "Industries" saved to the right field);
the run page "Leads this run touched" and its parameters; manual-only run / "Start now"; "Check only" when adding one;
Review: approve without a mailbox for JS (notes wait), "See the page first" gate, draft history and word diff,
reviewed-today count; per-mailbox signer field; Jobs paging; open role link and place beside a note; Help page
starters line; "?" shortcuts dialog; Expand all on folds; engine chip/banner reading `/api/engine`.
