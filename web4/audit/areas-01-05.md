# Feature-parity audit: catalogue areas 1-5 (accounts, getting started, profile & brief, finding, research)

Read-only audit of web4, 2026-12-07.

## MISSING or PARTIAL, most important first
1. Create a workspace and choose its kind (`POST /api/me/workspaces`), join with a code (`/api/me/join-requests`), switch workspace (no switcher, no chooser; `homeFor` reopens the same one), ask for a new workspace after deletion (`/api/me/workspace-request`). `app/Home.tsx` tells people to "create one in the current app".
2. Company research is not shown anywhere ("What we learned", "In the news", products, hiring, technology); research-question answers not shown.
3. Override and qualify (`POST /companies/{id}/requalify`) missing.
4. Brief fields not editable: `segments` (Kinds of company) in both modes, `keywords` for a job seeker. Seller onboarding saves "Industries" into `segments`, but the Brief page labels `keywords` as Industries, so setup input is invisible afterwards. Today's "Active campaign" summary gone.
5. Campaign gate (no active campaign) and campaign templates missing (`app/CampaignGate.tsx`, `seeker/SeekerGate.tsx`).
6. Sign-in page has no "Forgot password" link.
7. Job-seeker sources: one GitHub, one website only; no LinkedIn PDF, other documents, "Add all found"; cannot change sources after setup; no "Draft my profile" in Settings; no own-chat-assistant fill (copy prompt / paste JSON); `/setup/suggestions`, `/setup/regions-for` unused (per-value source quotes gone).
8. Reports and Triage unreachable (no nav link, no ⌘K palette).
9. Run detail lacks "Leads this run touched" (`GET /runs/{id}/leads`) and the run's params.
10. Start a run is `mixed` only: no manual-only run, no "Start now" after adding/importing/releasing.
11. Setup check is a count only: no item list with fix buttons; no way back into setup once done.
12. Fit-score spread (`/reports/fit`) missing; lead risks not shown; why-now only when no criteria.
13. Per-country footer preview missing; legal lines not in onboarding.
14. Proof-page editor missing (also hides the claims-check wording).
15. Notification bell missing (incl. "discovery paused while drafts wait").
16. Smaller: "Check only" for adding one company; run week tiles; "Suggest from my profile" on the brief page; welcome and end screens of onboarding; 14-place picker outside onboarding; job-seeker onboarding "Companies found" (`/runs/{id}/screening`); paste-a-list box; theme no longer in account menu (in Settings > Your account > Appearance).

Present: sign in, reset (pages), change password, sign out / everywhere, delete account, accept invitation, profile draft from website, who-to-reach, first leads, mailbox step, seller profile, signature, writing style, confirm profile, profile file round-trip, job-seeker profile, campaign editor, draft brief with AI, brief gaps, activate/pause campaign, add one company, upload, confirm websites, run options, discovery sources, candidate verdicts, make a lead, automatic discovery, live progress, cancel run, fit gate, hot lead, research again, country/company type.
