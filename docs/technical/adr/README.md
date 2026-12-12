---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-27 (5f6dee4)
applies_to: Phase 6
---

# Architecture decision records

An ADR records one architecturally significant decision: the context, what was decided, what it costs, and what was rejected. These follow [MADR](https://adr.github.io/madr/) in a shortened form ([template](../_templates/adr.md)).

**When to write one.** Write an ADR when a decision changes the structure (layers, processes, data stores), a quality attribute (safety, cost, recoverability), a dependency or platform, an interface others rely on, or how the system is built and deployed. Product rules and compliance policy go in [PLAN.md](../../PLAN.md) instead; an ADR may implement one (for example 0020 implements the country-rule skip).

**Rules.**

- An accepted ADR is never edited, except its `status` line.
- To change a decision, write a new ADR that supersedes it, and mark the old one `superseded by NNNN`.
- Numbers are never reused.
- Dates: 0001–0013 were decided in the plan approved on 2026-10-16, and were first committed with the Phase 0–3 code in c3d3228 (#1). Later records carry the date of the commit that introduced them.
- An ADR whose consequences include a known gap links the [register](../tech-debt-and-risks.md) entry.

## Index

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0001](0001-modular-monolith.md) | One modular monolith in layers | Accepted | 2026-10-16 |
| [0002](0002-the-table-is-the-queue.md) | The companies table is the work queue; the runs table queues runs | Accepted | 2026-10-16 |
| [0003](0003-sqlalchemy-alembic-sqlite-and-postgres.md) | SQLAlchemy 2 and Alembic over SQLite in development and Postgres in production | Accepted | 2026-10-16 |
| [0004](0004-langgraph-only-in-research-and-copy.md) | LangGraph only inside Research and Copy, as stateless subgraphs | Accepted | 2026-10-16 |
| [0005](0005-metered-decorator-and-ledger.md) | Every paid call goes through a Metered decorator that commits its own ledger row | Accepted | 2026-10-16 |
| [0006](0006-no-transaction-across-network.md) | No database transaction across a network call; one short write per lead with optimistic locking | Accepted | 2026-10-16 |
| [0007](0007-state-machines-emit-events.md) | Status changes only through transition tables, each writing an event | Accepted | 2026-10-16 |
| [0008](0008-ports-and-adapters.md) | Vendors behind ports; vendor JSON never leaves its adapter | Accepted | 2026-10-16 |
| [0009](0009-human-approval-and-imap-drafts.md) | A human approves every first email, and the engine only saves drafts over IMAP | Accepted | 2026-10-16 |
| [0010](0010-money-ids-and-time.md) | Integer micro-USD for money, UUIDv7 strings for ids, UTC for time | Accepted | 2026-10-16 |
| [0011](0011-operator-input-wins.md) | Operator input wins: the engine never overwrites a field the operator set | Accepted | 2026-10-16 |
| [0012](0012-server-side-safety-gates.md) | Safety gates are server-side and checked again before every draft or send | Accepted | 2026-10-16 |
| [0013](0013-single-operator-signed-sessions.md) | One operator, an Argon2 password and a signed stateless session cookie | Accepted | 2026-10-16 |
| [0014](0014-web2-replaces-web.md) | web2 replaces the first web app | Accepted | 2026-10-19 |
| [0015](0015-one-image-built-on-the-vm.md) | One Docker image, built on the VM, run as three containers | Accepted | 2026-10-19 |
| [0016](0016-doppler-for-secrets.md) | Secrets come from Doppler at container start | Accepted | 2026-10-19 |
| [0017](0017-supabase-session-pooler.md) | Supabase Postgres through the session pooler, with psycopg 3 and a small pool | Accepted | 2026-10-19 |
| [0018](0018-additive-only-migrations.md) | Migrations are additive, so the previous release can run on the newer schema | Accepted | 2026-10-19 |
| [0019](0019-policy-block-holds-never-suppresses.md) | A country-rule block found by a guard holds the lead; only suppression ends it | Accepted | 2026-10-21 |
| [0020](0020-policy-skip-is-a-tail-from-a-stage.md) | Skipping a country rule is per lead, from one stage onward, or for the whole workspace | Accepted | 2026-10-21 |
| [0021](0021-skips-acknowledged-at-approval.md) | Every skipped check is acknowledged at approval, and never sent automatically | Accepted | 2026-10-21 |
| [0022](0022-consent-belongs-to-the-recipient.md) | Consent belongs to the person who gave it | Accepted | 2026-10-20 |
| [0023](0023-discovery-stores-websites-unconfirmed-people.md) | Discovery stores websites, not names; searched people are confirmed by their employer | Accepted | 2026-10-21 |
| [0024](0024-row-level-security-and-least-privilege-roles.md) | Row-level security and three least-privilege Postgres roles | Accepted | 2026-10-23 |
| [0025](0025-tenant-bound-foreign-keys-and-multi-workspace-worker.md) | Composite tenant-bound foreign keys, and one worker scheduling every workspace | Accepted | 2026-10-23 |
| [0026](0026-revocable-sessions-and-fixed-permission-model.md) | Revocable, hashed sessions replace signed stateless sessions; permissions, not roles, gate every route | Accepted | 2026-10-23 |
| [0027](0027-credits-charged-once-per-lead-per-step.md) | A plan's credit for a step is charged once per lead, except rewrites, which charge every time | Superseded by 0034 | 2026-10-24 |
| [0028](0028-encrypted-credentials-and-oauth-for-customer-mailboxes.md) | Encrypted-at-rest credentials, OAuth for Microsoft/Google, and an SSRF guard for customer-supplied IMAP hosts | Accepted | 2026-10-23 |
| [0029](0029-shared-lead-directory-with-no-contributor-attribution.md) | A cross-workspace verified lead directory, with attribution structurally absent rather than filtered out | Accepted | 2026-10-26 |
| [0030](0030-rules-based-inbox-classification-no-model.md) | Reply classification is rules-only until a later phase, and only two categories act automatically | Accepted | 2026-10-26 |
| [0031](0031-multi-source-discovery-screened-before-intake.md) | Discovery looks in several sources, and screens every company against the brief before it becomes a lead | Accepted | 2026-11-06 |
| [0032](0032-discovery-roles-and-website-picks-by-closed-choice.md) | Discovery decides what a company is, and which site is its own, by closed choice | Accepted | 2026-11-14 |
| [0033](0033-cold-drafts-may-be-approved-without-a-person.md) | Cold drafts may be approved without a person, when a workspace switches it on | Accepted | 2026-11-16 |
| [0034](0034-one-ai-credit-balance-metered-per-call.md) | One balance of AI credits per workspace, used by every vendor and model call | Accepted | 2026-11-18 |
| [0035](0035-verified-guesses-and-real-time-catch-all-answers.md) | Address formats are tried only when a verifier proves them, and real-time resolvers settle catch-alls first | Accepted | 2026-11-18 |
| [0036](0036-outcomes-are-not-failures.md) | A company with nobody to write to is an outcome, not a failure | Accepted | 2026-11-19 |
| [0037](0037-one-worker-process-leads-in-parallel.md) | One worker process, leads in parallel, sized for about 15 workspaces | Accepted | 2026-11-19 |
| [0038](0038-mcp-server-for-workspace-admins.md) | An MCP server in the API process, for workspace admins only | Accepted; point 1 superseded by 0039, point 4 extended by 0040 and 0041 | 2026-12-01 |
| [0039](0039-mcp-sessions-so-apps-refetch-tools.md) | The MCP transport keeps sessions, so chat apps pick up new tools after a deploy | Accepted | 2026-12-02 |
| [0040](0040-chat-apps-may-edit-profile-and-campaigns.md) | Chat apps may edit the sender profile and campaigns, and still never send | Accepted | 2026-12-02 |
| [0041](0041-a-persons-plan-for-each-lead.md) | A person's plan for each lead, saved from the web app or a chat app | Accepted | 2026-12-02 |
| [0042](0042-emails-open-with-the-companys-own-facts.md) | Emails open with the company's own facts; a flagged email is never approved by itself | Accepted; the auto-approval rule of 0033 amended | 2026-12-02 |
| [0043](0043-hot-needs-every-must-have.md) | A lead is hot only when every must-have is met, and discovery's screen must see what a company does | Accepted | 2026-12-02 |
| [0044](0044-staff-switch-for-country-rules-off-by-default.md) | Platform staff switch the country rules, and they are off by default | Accepted; 0020 and 0021 amended | 2026-12-02 |
| [0045](0045-a-flat-price-per-lead.md) | A customer pays a flat price per lead, not per call | Accepted; supersedes the charging part of 0034 | 2026-12-02 |
| [0046](0046-open-must-haves-do-not-cap-the-score.md) | An open must-have does not cap the fit score, and hot starts above 75 | Accepted; the hot rule of 0043 superseded | 2026-12-03 |
| [0047](0047-one-app-two-kinds-of-workspace.md) | One app, two kinds of workspace: seller and job seeker | Accepted | 2026-12-03 |
| [0048](0048-public-proof-of-work-page.md) | A public proof-of-work page for each note, published only by a person | Accepted | 2026-12-03 |
| [0049](0049-archived-leads-are-hidden-not-moved.md) | An archived lead is hidden and left alone, not moved to a status | Accepted | 2026-12-07 |
| [0050](0050-sign-in-by-an-emailed-link.md) | Sign-in by an emailed link, never for platform staff | Accepted; adds to 0026 | 2026-12-07 |
| [0051](0051-web4-one-app-for-both-kinds-of-workspace.md) | One React app for both kinds of workspace, rebuilt as web4; web3 retired | Accepted; builds on 0047 | 2026-12-07 |
| [0052](0052-a-user-activity-log-separate-from-the-audit-log.md) | A user activity log, separate from the audit log | Accepted | 2026-12-08 |
| [0053](0053-role-families-decide-a-job-seekers-voice.md) | Role families decide a job seeker's voice, contacts and sources | Accepted; being built | 2026-12-08 |
| [0054](0054-blocked-job-sites-are-linked-to-never-read.md) | Blocked job sites are linked to, never read | Accepted | 2026-12-08 |
| [0061](0061-profile-versions-and-a-repeated-setup-that-keeps-what-is-saved.md) | Every profile save keeps what it replaced; a repeated setup asks keep, fresh or skip | Accepted | 2026-12-10 |
| [0060](0060-staff-empty-a-workspaces-leads-and-every-opt-out-survives.md) | Staff can empty a workspace's leads; every opt-out survives (LinkedIn suppressions) | Accepted | 2026-12-10 |
| [0063](0063-last-use-is-stamped-on-the-request-path.md) | A workspace's last use is stamped on the request path, at most once an hour | Accepted | 2026-12-11 |
| [0064](0064-hot-leads-are-fact-checked-and-rescored-once.md) | Hot leads are fact-checked against their deep pages and rescored once | Accepted | 2026-12-11 |
| [0065](0065-cost-in-dollars-price-in-credits.md) | Cost in dollars, price in credits: every model call records its real cost | Accepted | 2026-12-11 |
| [0066](0066-server-made-pdf-job-search-report.md) | A server-made PDF job search report, drawn by WeasyPrint from the workspace's own data | Accepted | 2026-12-12 |
| [0058](0058-vendor-and-source-statistics-live-only-in-a-staff-analytics-dashboard.md) | Vendor and source statistics live only in a staff analytics dashboard; each call records its key | Accepted; API built, UI pending | 2026-12-11 |
| [0059](0059-one-key-in-use-per-vendor-from-one-store.md) | One key in use per vendor, from one store, every key tried before any is tried again | Accepted
| [0056](0056-keep-every-vendor-answer-whole.md) | The directory keeps everything vendors tell us: whole answers, people known by LinkedIn, company facts, and what a deleted lead or customer held | Accepted | 2026-12-10 |
| [0057](0057-customers-never-see-vendors-sources-or-the-directory.md) | Customers never see vendors, sources or the directory; staff still do | Accepted | 2026-12-11 |
| [0055](0055-shared-cache-for-public-vendor-answers.md) | A platform cache of public vendor answers shared by all workspaces; verifier answers stay per workspace | Accepted | 2026-12-09 |
