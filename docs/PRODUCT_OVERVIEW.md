# Outbound: who it serves and what it does

As of 8 December 2026. Outbound is in an invite-only alpha.

## What Outbound is

Outbound is a web application that finds companies worth writing to, researches them, finds the right person, writes a short personal message and waits for a human to approve it. The application never sends anything: an approved email is saved as a draft in the user's own mailbox, and LinkedIn messages are copied and sent by hand.

One engine serves two audiences: people selling to businesses, and people looking for a job.

1. **Find** companies, from the user's own list or from search.
2. **Screen and research** each one against what the user is looking for.
3. **Find a person** and a deliverable email address.
4. **Write** an email and LinkedIn messages in the user's voice.
5. **Review:** the user reads, edits, approves or rejects.
6. **Draft:** approved emails land in the user's Drafts folder.

## Who it supports

Every account belongs to one or more workspaces, and each workspace is one of two kinds. The kind is chosen when the workspace is made and cannot change.

| Kind of workspace | Typical user | Goal | Wording in the app |
|---|---|---|---|
| Customer Search (seller) | Founder, sales or growth team in B2B | Win customers | Accounts, Outreach drafts, ICP brief |
| Job Search | Engineer looking for a job | Reach employers directly | Companies, Intro notes, Target profile |

| Role | What they can do |
|---|---|
| Workspace admin | Everything in the workspace, including settings, team, mailboxes and chat app connections |
| Workspace member | Day-to-day work on records and messages, with fewer settings |
| Platform admin (staff) | Admin console: customers, plans, credits, vendor keys, AI models, activity. No access to lead content |
| Platform superadmin (alpha only) | The above, plus read-only access to any workspace |

## Indexes and data sources

These are the indexes Outbound searches to find companies, roles and people. "Free" means no key and no per-call charge to us.

### Finding companies

| Index | What it holds | Used for | Access and cost | Limits to know |
|---|---|---|---|---|
| Open-role search | Roles on public job boards and careers pages, found by web search and confirmed on the page itself | Job seekers (asked first) | Paid web search | A role is kept only if the board or page lists it |
| Y Combinator directory | YC's companies, from the public yc-oss mirror, rebuilt daily | Both, when start-ups are wanted | Free | Y Combinator companies only |
| Hacker News "Who is hiring?" | The monthly hiring thread | Job seekers | Free | Newest month only; English, tech-heavy |
| Curated company job boards | 247 companies' public boards, kept in our code | Job seekers | Free | Hand-picked list, last checked 4 December 2026 |
| Tech.eu Funding Explorer | European start-ups by recent funding round | Both, for European searches | Free, licensed CC BY 4.0 (must be cited) | Europe only |
| Companies House | The UK company register, searched by industry code | Sellers, UK searches | Needs a key | Lists companies, not who is hiring; not checked with live use |
| Exa | AI company search and "companies like these" | Both | Paid key | Only when a key is set; not checked with live use |
| Web list pages | Rankings and round-ups found by web search (Tavily), read by an AI model | Both | Paid search and model | Quality depends on the page |

How they are chosen: only sources that suit the brief and are set up are asked. Those whose leads passed the fit check most often in the last 90 days are asked first. Reports shows this as "Where good leads come from".

In this week's live job-seeker searches, the Y Combinator directory, open-role search and job boards were seen at work. Which paid sources are switched on in production should be confirmed in the admin console.

### The curated job board list

| Board system | Companies | | Company size | Companies |
|---|---|---|---|---|
| Greenhouse | 128 | | Scale-up | 112 |
| Ashby | 69 | | Large | 71 |
| Lever | 42 | | Start-up | 64 |
| Keka | 7 | | | |
| Workable | 1 | | | |

97 of the 247 are marked as offering remote roles.

### Reading open roles

Open roles are read from the public feeds of Ashby, Greenhouse, Lever, Workable and Keka, and from companies' own careers pages. Workable and Keka are used only when the company's own pages point to them; Keka's feed is undocumented.

### Finding people and email addresses

| Step | Services |
|---|---|
| Research a company | Web search and page reading (Tavily), the company's own website, an AI model |
| First place to look for an address | Outbound's shared directory of verified addresses (free) |
| Find an address | Hunter, then Icypeas (default order; staff can change it) |
| Check an address | MyEmailVerifier, with other checkers available |
| Catch-all mail servers | A separate resolver service (Scrubby by default; Enrichley and OrbiSearch also built) |
| A job seeker's own work | Résumé, GitHub, websites, LinkedIn PDF export (their LinkedIn address is never opened) |

### Gaps

- No index of Indian job boards, and no Indian company register.
- No index of US company registers; US coverage comes from the sources above.
- No LinkedIn company or job index. A person's LinkedIn address is found by public web search; profile pages are never opened.
- People Data Labs is not integrated.

## For job seekers

A job seeker uploads a résumé and gets a list of fitting employers, a person to write to at each, and a note backed by their own work.

| Need | What Outbound does |
|---|---|
| Quick setup | Reads the résumé (PDF or Word), plus optional GitHub accounts, websites, LinkedIn's PDF export and other documents, then suggests the profile. Nothing is saved until confirmed |
| Say what they want | Target roles, places (India, US, Europe, single countries, Remote), company sizes and deal-breakers |
| Truthful claims | The person confirms every proof point. Claims the profile does not support are cut or flagged |
| Find employers | Public company directories and search, Hacker News "Who is hiring?", and a curated list of public job boards |
| Preview before committing | A small search during setup shows a few matches and a sample note |
| See open roles | A Jobs page lists roles from company job boards (Ashby, Greenhouse, Lever, Workable, Keka) and careers pages, marked Close match or Related |
| Reach the right person | Prefers recruiters and engineering managers; otherwise the note asks who the right person is |
| Stand out | A private web page per company showing relevant work. Editable, and public only after approval |
| Track results | Records Replied, Interview, Not hiring in my country or No, and counts them in Reports |

## For sellers

A seller describes their ideal customer once and receives researched, scored accounts with drafts ready to review. It is designed for about 5–50 new companies a week.

| Need | What Outbound does |
|---|---|
| Describe the offer | A sender profile (company, offer, signature, footer details, voice) used in every email |
| Define the ideal customer | An editable brief with must-haves, good signs and rule-outs, drafted by AI from the campaign and profile |
| Find accounts | Own list or website upload, webhook intake, and discovery from the Y Combinator directory, Companies House (UK), company search and web list pages |
| Avoid poor fits | Companies are screened before they become leads. Each criterion is shown as met, not met or unknown, with its source |
| Prioritise | A fit score out of 100; above 75 is "hot" |
| Reach decision-makers | Finds people by role, then finds and verifies the email address through several vendors |
| Use LinkedIn too | A connection note and first message per decision-maker, copied and sent by hand |
| Save review time | Optional automatic approval of lower-scoring ("cold") drafts; off by default |
| Learn what works | Reports on the funnel, cost, writing quality and which sources produce good leads |

The company search and UK register discovery sources have not yet been checked with live use.

## Features for everyone

| Area | Features |
|---|---|
| Daily work | Today dashboard, To approve queue, Needs you (held, failed, waiting for credits), records list with filters and archive, search runs, command palette, guided tour, notifications |
| Control | Edit, approve or reject every message; "Not a fit" adds a rule-out; start or stop automatic work; automatic search about four times a day, pausing when 50 drafts wait |
| Mailboxes | Microsoft 365, Google, or any IMAP account with an app password. Reads Sent to record what was sent, and the inbox for opt-outs and hard bounces |
| Team and account | Invitations, join requests, roles, password or emailed sign-in link, light and dark appearance |
| Integrations | Webhook intake per workspace; personal API tokens |
| Chat apps (MCP) | Admins can ask Claude, ChatGPT, Gemini, Cursor, VS Code and others about the workspace, add companies, retry a lead, mark LinkedIn messages sent and edit the profile or a campaign. Approving and sending stay in the web app |

**Staff admin console:** customers and invitations, plans and AI credits, vendor keys and spending caps, AI model configuration, a shared directory of verified addresses, platform settings, audit log, and a user activity log with an opted-in marketing export.

## Safety, pricing and current limits

**Safety rules**

- Nothing is sent by the application, and nothing is drafted without approval. The one exception is a seller's opt-in auto-approval of cold drafts, which still only creates drafts.
- Do-not-contact lists, safe-to-send checks and opt-outs are enforced on the server, and checked again right before each draft.
- Per-country legal rules exist but are off unless staff switch them on.
- Each workspace's data is isolated in the database. People can ask to be removed from the shared directory.

**Pricing:** AI credits per lead.

| Outcome of a lead | Credits |
|---|---|
| Reaches an email or LinkedIn message | 10 |
| Researched but not reached | 4 |
| Screened out before becoming a lead | 0 |

Plans are Free, Starter and Pro, with documented defaults of 100, 2,000 and 10,000 credits a month. Staff can change these and grant extra credits.

**Not available yet**

- Follow-up emails and automatic sending
- Handling of replies beyond opt-outs and bounces
- Self-service sign-up, billing, two-step sign-in, sign-in with Google or Microsoft

## Where this comes from

For more detail see the [user manual](USER_MANUAL.md) and the [product plan](PLAN.md). Update this page when a feature or user kind changes.
