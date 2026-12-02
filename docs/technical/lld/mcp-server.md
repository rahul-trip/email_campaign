---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-02
applies_to: Phase 6 (after the alpha features)
---

# MCP server

**Code:** `outbound/api/mcp/server.py`, `outbound/api/mcp/access.py`, `outbound/api/mcp/tools_read.py`, `outbound/api/mcp/tools_write.py`, `outbound/api/mcp/oauth.py` (OAuth provider), `outbound/services/oauth.py` (`OAuthService`), `outbound/api/routers/oauth.py` (consent API), `web3/src/app/Public.tsx::ConnectApp` (consent page), `outbound/api/routers/integrations.py` (personal tokens, connected apps), `outbound/services/identity.py` (`IdentityService.create_api_token`, `authenticate_token`), `outbound/db/identity.py::ApiTokenRepository`, `OAuthClientRepository`, `OAuthGrantRepository`, `outbound/db/models.py::ApiTokenRow`, `OAuthClientRow`, `OAuthGrantRow` · **Layer:** db → services → api · **Tests:** `tests/api/test_mcp.py`, `tests/api/test_mcp_oauth.py`, `web3/e2e/screens.spec.ts` · **Decision:** [ADR 0038](../adr/0038-mcp-server-for-workspace-admins.md)

## Purpose

Workspace admins ask about their workspaces from the chat app they already use (Claude, ChatGPT, Cursor, Claude Code) instead of opening the web app. The Model Context Protocol is how those apps call outside tools. This module serves an MCP server from the API process and decides, on every call, which workspace a chat app may read.

## Responsibilities

- Serve MCP over Streamable HTTP at `/mcp`, answering in JSON, with sessions for 2025-11-25 apps so they refetch the tools after a deploy.
- Accept a bearer token, and find the person behind it.
- Open only a workspace that person is an **admin** of, and refuse everything else.
- Answer each tool with what the web app shows for the same question.
- Allow three small actions, and answer every other request with why it is web-only and a link to the page.
- Let a person make, list and revoke their personal tokens (Settings → Integrations).
- Sign chat apps in by OAuth 2.1, after a signed-in admin approves them, and let the person disconnect them.

## Public interface

| Thing | Where |
|---|---|
| `POST /mcp` | MCP JSON-RPC: `tools/list`, `tools/call` (and the SDK's other methods) |
| `GET /.well-known/oauth-protected-resource/mcp` | Protected-resource metadata, named in the `401`'s `WWW-Authenticate` |
| `GET /.well-known/oauth-authorization-server` | OAuth metadata: the endpoints below, PKCE `S256`, scope `outbound` |
| `POST /register`, `GET /authorize`, `POST /token`, `POST /revoke` | OAuth 2.1, served by the SDK over `oauth.py::Provider` (only when `APP_BASE_URL` is https or loopback) |
| `/connect?request=…` (web3) and `GET/POST /api/oauth/sign-ins/{request_id}` | The consent page and its API |
| `GET/POST/DELETE /api/integrations/mcp…` | Personal tokens and connected apps ([API reference](../api/api-reference.md#integrations)) |
| `MCP_ENABLED` | Turns the server off ([configuration](../operations/configuration-reference.md)) |

## How it works

### One app, one more set of routes

`outbound/api/mcp/server.py::build` makes an `MCPServer` (official MCP Python SDK, 2.x) with a token verifier and the read tools. `server.py::mount` asks the SDK for its Starlette app and adds a route to the FastAPI app for each of its paths (`/mcp` and the metadata path), each handing the request to the SDK's app, so the SDK's own bearer-token middleware runs. The routes are added before the page route, which would otherwise claim `/mcp`. `server.py::lifespan` runs the SDK's session manager while the app serves; without it a call fails, so a test client must be used as a context manager (`with TestClient(app)`).

**Sessions, and how an app learns of an update.** The transport keeps sessions (`stateless_http=False`): an app on the 2025-11-25 protocol calls `initialize`, gets an `Mcp-Session-Id` and sends it with each call. The session keeps nothing of ours: every call still verifies the token and opens the workspace afresh (a demoted admin or a revoked token is refused on the next call). It is tied to the token's owner, closes after 30 idle minutes, and the SDK caps how many are open. A deploy restarts the API, which forgets every session; the app's next call answers 404 and the protocol makes it initialize again, which fetches the current tools, prompts and resources. Apps on the 2026-07-28 protocol need no session: `tools/list` says `ttlMs` 0 (do not cache), and their `subscriptions/listen` stream (served by the SDK's default handler) drops on a restart, after which they listen again and refetch. An app that ignores both and calls a tool that is gone gets "it was renamed or removed in an update; reconnect" (`server.py::OutboundServer.call_tool`); an old `web_app_only` request is answered in words, naming the tool that does it now (`tools_read.py::RENAMED`). Sessions live in memory, so the API must stay one process (it is); a second would need sticky routing ([ADR 0039](../adr/0039-mcp-sessions-so-apps-refetch-tools.md), [R-59](../tech-debt-and-risks.md#r-59--p3--mcp-sessions-live-in-the-api-processs-memory-so-the-api-must-stay-one-process--open); [runbook](../operations/runbooks/mcp-chat-app-errors.md)). Tests open a session as an app does (`tests/api/test_mcp.py::session`); `tests/api/test_mcp_presentation.py` checks the 404 and the reconnect messages.

The SDK's DNS-rebinding guard is off: it compares the `Host` header with a fixed list, which would refuse the production host, and with bearer tokens and no cookie there is nothing for a rebinding page to use.

### From a token to a person

`access.py::TokenCheck.verify_token` (the SDK's verifier) calls `IdentityService.authenticate_token` in a worker thread. A token is accepted when it starts with `outbound_`, its SHA-256 hash is in `api_tokens`, it is not revoked or expired, it is not a refresh token, and its person is active. The person and their memberships, read in the same transaction, ride on the SDK's access token (`claims["outbound_caller"]`); the SDK makes it available to the tool through `get_access_token()`. `last_used_at` is written at most every five minutes.

A token is revoked by its owner, and for every token of a person by a password change or reset (`IdentityService.change_password`, `reset`), a disabled account (`AdminService.set_user_status`) and staff signing them out everywhere (`AdminService.sign_out_everywhere`). A disabled person's token is refused even before that, by the status check.

### Tool design

Following current practice for tools that language models call (Anthropic's guidance on writing tools for agents, the MCP spec's tool fields):

- **Names and titles.** Every public name starts with `outbound_` (`access.py::PREFIX`, registered by `access.py::tool`), so the tools stay distinct beside other servers' in a chat app; internally (permissions, logs) the short name is used. Each tool has a human title (`access.py::TITLES`), in the tool and in its annotations.
- **Annotations.** Read tools: read-only, idempotent, closed world. Actions: not read-only, never destructive; adding and retrying reach the web.
- **Concise by default.** `response_format` (`concise`, `detailed`) on `get_overview`, `search_leads`, `get_lead`, `get_lead_activity`, `list_review_queue`, `get_draft` and `get_report`; `get_draft` concise leaves out lint reports, version numbers and the lead's research record (`tools_read.shape`, `LIST_NOISE`).
- **Bounded answers.** A page whose JSON would pass `MAX_ANSWER` (60,000 characters, about 15k tokens) is halved until it fits and says `truncated: true` with a `note` naming the next offset.
- **Declared shapes.** Every list returns the `Page` model (`items`, `total`, `showing`, `offset`, `limit`, `next_offset`, `truncated`, `note`), so its `outputSchema` describes it.
- **Fourth round of long chats (2026-12-02).** Argument errors read as one plain sentence per field (`server.py::OutboundServer.call_tool`, `plain_validation`), never pydantic text. Edit previews label each field as the web app does, never show personal fields' values, carry the proposed campaign's `brief_gaps` and `title_warnings` (`routers/settings.py::campaign_warnings`, which also warns on titles that find recruiters or HR staff, `domain.ranking.is_hiring_role`) and, for a new minimum fit, the `impact` on current leads. `set_lead_plan` says what it `replaced`. The triage follows a plan for LinkedIn, flags an email and a LinkedIn note to the same person (`one_channel`), marks `plan_due`, and picks a LinkedIn contact who is not a recruiter (`present.better_contact`, also in `list_linkedin_messages one_per_company`). Plans say the day they were saved. Activity advice knows when no AI credits are left. Settings and the sender profile answer short (`present.workspace_settings`, `sender_profile`; web addresses as set or not set). Guide topic `words` explains Outbound in plain words. An unknown `web_app_only` request is said as such, not as an update.
- **From the eight longer chats (2026-12-02).** Suggestions never offer a change in one tap (no "Yes, add them", no "Retry X": a change is asked for in the person's words). With no AI credits left, a lead a retry could fix says it must wait for them. A candidate research turned away reads "Added, then did not fit after research" and counts as rejected (`present.candidate_row`, `candidate_summary`); `get_run` says where its leads stand now (`present.leads_now`) beside the step counts; a run's calls are named by job, not vendor (`present.call_row`). The sender profile leaves out the sender's own contact details and address unless asked for (`present.sender_profile`); a draft answers with the email, who it is to and the address's state, not the lead's record (`present.draft`); activity facts lose raw web links (`present.no_links`). A name that matches nothing gets the closest lead names (`tools_read.py::closest_leads`, `difflib`). `blockers` also say when no AI credits are left and when country rules are off. LinkedIn `one_per_company` picks the lead's own contact and says how many companies out of how many messages; the briefing counts both. Old count notices are marked `history`; usage says what renewal does to granted credits. `web_app_only` answers plainly what Outbound cannot do at all (reminders, export, notes on a lead, a pause for one lead) and links Compliance and the public Remove my data page.
- **What to ask next.** `access.py::tool` wraps every tool so its answer carries `follow_ups` (`access.py::suggest`, `present.follow_ups`): two or three questions in the person's words built from the answer ("Why did Greptile stop?", "Only the flagged ones, and why", "Show the next 10"). The server instructions tell the chat app to offer them; the card shows them as buttons that send the question (`ui/message`). The briefing and overview also carry `blockers` (`present.blockers`: no mailbox connected).
- **Filters a chat needs.** `list_review_queue` takes `hot`, `flagged`, `follow_ups` and `company` and says why a draft was flagged (`present.flag_reason`, from the copy checker's issues); `list_linkedin_messages` takes `one_per_company` (`others_here` counts the rest) and marks `email_waiting` (the same person has an email in Review); `list_run_candidates` takes `decision` and its `note` counts decisions and the commonest reasons for not fitting (`present.candidate_summary`). A search that matches nothing says so in `note`. `outcome` says `retry_helps` and that a retry would only wait with no credits; `add_targets` numbers rows in the order given, echoes the person, names a repeat ("Same as row 1") and a malformed website.
- **Said as the app says it.** Concise answers go through `outbound/api/mcp/present.py`, which words them the way the web app does (`web3/src/lib/status.ts::companyStatus`, `web3/src/pages/Attention.tsx`, `web3/src/app/Bell.tsx::describe`). A lead row is `present.lead_row`: `n`, `state` ("Stopped at research", "No email we could prove", "Held: Address not proven"), `why` (`present.plain_reason` strips exception and vendor names: "A data provider's usage limit was reached"), `next_step`, `tries` clamped to the maximum, `next_try_at` only when it is in the future. Review and LinkedIn rows carry a `preview`, not the whole text (`review_row`, `linkedin_row`); candidates, runs, reports, credits, discovery, the engine and notifications have their own (`candidate_row`, `run_row`, `report`, `credits`, `discovery`, `engine`, `notice_text`). `get_lead` concise is `present.lead_detail`; `get_lead_activity` concise is `present.activity`, which folds the engine's retry loop into one line with `times`. The briefing groups every lead that needs a decision by reason (`present.by_reason`). `response_format="detailed"` returns the raw route answers unchanged (so `tests/api/test_mcp.py` can compare them with the web routes); `tests/api/test_mcp_presentation.py` fails if an exception name, a vendor, "(system)" or more tries than allowed reaches a concise answer.
- **Arguments say where they come from.** Every id argument names the tool that gives it; filters such as LinkedIn's `state`, `unread_only` and `targets` are described.
- **Icons.** The server lists the web app's icons.
- Progressive tool discovery is left to the chat app (hosts defer tool definitions themselves); the server keeps its tool list small and its descriptions specific.

### Starters and setup

- **Starters (MCP prompts, `outbound/api/mcp/prompts.py`):** `daily_briefing`, `whats_waiting`, `why_did_this_lead_stop` (argument `company`), `hot_leads`, `linkedin_to_send`, `weekly_report` (argument `days`); each takes an optional `workspace`. Each returns one plain request naming the tools to use; none changes anything. A test checks every tool a starter names exists.
- **Setup in the web app:** the *Chat apps (MCP)* card leads with `web3/src/ui/ConnectGuide.tsx`: a tab per app (Claude, ChatGPT, Gemini, Claude Code, Gemini CLI with Antigravity CLI, Cursor, VS Code, Other), checked against each vendor's documentation on 2026-12-01, with its steps, the address to copy, install links for Cursor (`cursor://anysphere.cursor-deeplink/mcp/install?name=outbound&config=<base64 {url}>`) and VS Code (`vscode:mcp/install?<{name,type:"http",url}>`), and the Claude Code command. **I've added it: check the connection** polls `GET /api/integrations/mcp` every 3 seconds for up to ten minutes and turns to *Connected* when a new connected app appears or a token or app is used.
- **Finding it:** a one-time suggestion on Today for admins with no connected app or token (`web3/src/ui/ChatAppsNudge.tsx`, dismissed per browser), **Connect a chat app** in the account menu (members get the help page), and a public help page at `/help/chat-apps` (`Public.tsx::ChatAppsHelp`).

### MCP Apps: answers as a card

Eleven tools: `outbound_get_briefing`, `outbound_get_overview`, `outbound_search_leads`, `outbound_triage_hot_leads`, `outbound_get_lead`, `outbound_list_review_queue`, `outbound_list_linkedin_messages`, `outbound_list_runs`, `outbound_get_run`, `outbound_get_usage` and `outbound_get_report` carry `_meta.ui.resourceUri = ui://outbound/app.html` (`access.py::tool(app=True)`, `APP_URI`). The page is `outbound/api/mcp/app.html`, registered through the SDK's Apps extension (`server.py`, `Apps().add_html_resource`, served as `text/html;profile=mcp-app` with `prefersBorder`). A chat app that supports MCP Apps (spec 2026-01-26) renders it in a sandboxed iframe; one that does not uses the same answer as data, so nothing depends on the card.

- **Protocol (postMessage JSON-RPC):** `ui/initialize` (protocol `2026-01-26`, `appInfo`, `appCapabilities.availableDisplayModes: ["inline"]`) → `ui/notifications/initialized`; it renders `ui/notifications/tool-result` (`structuredContent`), picks the view from `hostContext.toolInfo.tool.name` (or the answer's shape), applies `hostContext.styles.variables` and `theme`, answers `ping` and `ui/resource-teardown`, and reports its size with `ui/notifications/size-changed`.
- **Actions:** *Next* / *Previous* call the same tool again through the host (`tools/call` with the original arguments and a new `offset`; only when `hostCapabilities.serverTools`); *Open in Outbound* / *Open in Review* use `ui/open-link` with the answer's `web_url` (only with `openLinks`); *Ask about it* / *Show emails to approve* send a question to the chat (`ui/message`). On a LinkedIn message still to send, **Mark sent** calls `outbound_mark_linkedin_sent` through the host: the person's own click, refused with the server's sentence for a read-only connection. Nothing approves or sends email from the card.
- **Views:** briefing (tiles, up to three rows per section with *See all N*, empty sections hidden); overview; leads; one lead; Review; LinkedIn messages (note, message, profile link, *Mark sent*); runs; one run (searches, leads, spend); AI credits (used, left, allowance, a meter, what waits); reports, one card per kind (`report` in the answer: funnel, cost, daily with a chart, quality, sources, fit with a chart, discovery plan).
- **Links:** these tools add `web_url` (the overview, each lead row, the lead, each draft, each LinkedIn message's lead, each run, the run, the plan page, Reports).
- **Safety:** everything is set with `textContent`, never as HTML (the data holds web text); the page loads nothing from the network, so the host's default CSP applies; it only reads messages from its parent window.
- **Discovery:** the server lists the extension `io.modelcontextprotocol/ui` in `server/discover` (protocol 2026-07-28); older protocols have no place for server extensions, and there a host finds the page through each tool's `_meta.ui`.
- **Tests:** `tests/api/test_mcp.py` (which tools point at the page, the resource, the capability, the links) and `web3/e2e/mcp-app.spec.ts`, where a stand-in host loads the real page in a sandboxed iframe and checks the handshake, every view, paging through `tools/call`, links, messages, sizing, refusals, and that web text is never run as HTML.

### Agent evaluation

`scripts/mcp_agent_eval.py` checks that a model can operate Outbound with only what the server gives it. It connects to a local fake-vendor server (`scripts.e2e_server`) with a personal token, hands the server's instructions and tool list to the project's LLM, and runs ten requests an admin would make, recording the tools called, tool errors and the answer. It calls the model provider, so it is run by hand and is not part of the test suite. A check-only `add_targets` before asking counts as allowed (it saves nothing). With DeepSeek V4.1 Flash (2026-12-01) it scores 10 of 10: the briefing answers "what needs me?" in one call and a lead by name in one call (before these changes: 8 of 9, and three calls for one lead).

### Signing in by OAuth

Claude.ai and ChatGPT add a server by its address and sign in; they cannot take a pasted token. `server.py::build` gives the SDK an authorization-server provider (`oauth.py::Provider`) when `APP_BASE_URL` is https or loopback (`server.py::oauth_possible`), and a plain token verifier otherwise. The SDK serves the endpoints and checks the protocol: PKCE with S256 only, the exact registered redirect address at `/authorize` and again at `/token`, code expiry, a confidential client's secret. The provider only stores and looks things up, through `services/oauth.py::OAuthService`:

0. **Client ID Metadata Document** (the MCP spec's preferred way since 2026-07-28). An app may skip registering: its `client_id` is the https URL of a JSON document describing it. `Provider.get_client` sees an https client id and `OAuthService.client_from_document` reads the document through `providers/client_metadata.py::fetch_client_metadata`: https only, a path, no fragment or credentials; the host must resolve to public addresses (`netguard`) and the request goes to the checked address with the original name for TLS; no redirect; at most 10 KB in 5 seconds; `client_id` must equal the URL; no secret, public clients only, authorization code flow; redirects as for registration. The app is kept in `oauth_clients` (id = the URL, `fetched_at`) and read again after a day; a document that cannot be read or used makes the app unknown. New apps count against the 60-an-hour cap. The consent page names the site that publishes the document (`verified_host`). The metadata says `client_id_metadata_document_supported: true` (`server.py` serves its own copy of the metadata route).
**Loopback callbacks (RFC 8252 §7.3):** a native app listens on whatever port it is given, so a registered loopback redirect (`http://localhost/callback`, `http://127.0.0.1/callback`) matches on any port, with scheme, host, path and query still exact (`oauth.py::Client.validate_redirect_uri`). Claude Code's metadata document registers exactly these port-less callbacks.
1. **Register.** A chat app posts its metadata to `/register`; `OAuthService.register` keeps it in `oauth_clients`. Redirect addresses must be https, a loopback http (desktop apps), or an app's own scheme (`cursor://…`); `javascript:`, `data:`, `file:`, fragments and other http are refused. At most 60 registrations an hour, since registration is open to anyone.
2. **Authorize.** `/authorize` checks the client and redirect, then `OAuthService.open` stores a sign-in in `oauth_grants` (the PKCE challenge, state, redirect; only the hash of its random id) and the browser goes to `{APP_BASE_URL}/connect?request=<id>`. It lasts ten minutes.
3. **Consent.** The web3 page (`Public.tsx::ConnectApp`) sends a person who is not signed in to the sign-in page and back. It shows the app's name, the host it will send them back to, and the workspaces it will reach (their admin ones), from `GET /api/oauth/sign-ins/{id}`. **Approve** (`POST`, cookie and CSRF header) mints a single-use code, stores its hash and returns the app's redirect with `code` and `state`; **Refuse** returns `error=access_denied`. Either answer is given once (`OAuthGrantRepository.decide` is a conditional update). A person who is an admin of no workspace cannot approve (`403 not_an_admin`). Approval writes the audit row `mcp_app_authorized`.
4. **Token.** `/token` with the code and the PKCE verifier: `OAuthGrantRepository.use` spends the code once (a replay is `invalid_grant`), and `api_tokens` gets an `oauth_access` token (an hour) and an `oauth_refresh` token (30 days) with the app's `client_id`. A refresh spends the old refresh token (`ApiTokenRepository.revoke_if_live`; of two racing uses one fails) and issues a new pair.
5. **Use.** `Provider.load_access_token` answers for every bearer at `/mcp`, OAuth access tokens and personal tokens alike, through `IdentityService.bearer`; a refresh token is never accepted there.
6. **Revoke.** `/revoke`, or **Disconnect** in Settings (`DELETE /api/integrations/mcp/apps/{client_id}`), revokes every token that app holds for the person. A password change, a disabled account and staff signing someone out everywhere revoke OAuth tokens with the rest.

Expired sign-ins are deleted a day after they expire, when the next one opens. Because `/authorize` is open to anyone holding a client id, it refuses (`temporarily_unavailable`, sent back to the app's redirect) while 20 sign-ins of that app, or 500 in all, are waiting for an answer (`OAuthService.open`); an answered or expired sign-in no longer counts.

### Read-only tokens

A token may be **read only** (`api_tokens.read_only`, migration 0034): a checkbox when a person makes a personal token, and on the consent page when they approve a chat app (`oauth_grants.read_only`; the access and refresh tokens inherit it, and so does every refresh). The flag rides on the SDK's access token beside the person (`claims["outbound_read_only"]`), and `Access.open` refuses every action for it before opening the workspace: "This connection is read-only…", with how to get a token that can act. Read tools, `web_app_only` included, work as usual. Settings lists each token and app as *Read only* or *Read and act*. There are two OAuth scopes: `outbound` (everything) and `outbound:read`. An app that asks only for `outbound:read` gets a read-only sign-in whatever the person ticks (the consent page shows the box ticked and locked, `SignInOut.read_only_requested`); the token response's `scope` says which one was granted, and a refresh keeps it (asking for more is the SDK's `invalid_scope`).

### Client secrets

A confidential client's secret is sealed with `SECRETS_KEYS` (AES-256-GCM, bound to the client id; `OAuthService._seal`, migration 0035) and opened only to hand to the SDK, which compares it. A secret stored in the clear before 0035 is sealed the next time the app is looked up. One that cannot be opened (a key removed, or a value copied from another app) makes the app unknown, so its requests get `invalid_client`. Without `SECRETS_KEYS`, only public clients can register.

### From a person to a workspace

Every workspace tool opens its workspace through `access.py::Access.call(tool, workspace)`:

1. The person comes from the access token (above).
2. Their admin workspaces are read again (`IdentityService.workspaces_of`, keeping `role is ADMIN`). A superadmin's other workspaces come back with no role and are dropped.
3. `workspace` (slug or id) picks one; left out, it is the only one, or the tool asks which. Not an admin there and no such workspace get the same refusal.
4. A suspended workspace is refused.
5. The tool's permission (`tools_read.PERMISSIONS` or `tools_write.PERMISSIONS`) is checked with `can(Principal(user, role=ADMIN), …)`; for a write, a read-only token is refused, and so is a workspace past its access date (`deps.py::access_ended`).
6. The services are built by the app's `ServicesSource.for_tenant(workspace, actor="user:<id>", read_only=…)`, exactly as for a web request: row-level security, the meter and the state machines apply unchanged.
7. `Access.open` gives the tool the same services plus the workspace and `Opened.link(path)`, the web app's address for a page in that workspace (`{APP_BASE_URL}/w/{slug}{path}`).
8. `mcp_tool_called` is logged with the tool, workspace, outcome (`ok`, `refused`, `failed`) and duration; never the arguments.

A failure becomes a message the model can relay (`access.py::_explain`): the same words the web app's error handlers use. An unexpected error is logged with `log.exception` and the model is told only that something went wrong.

### The tools

Each tool calls the web app's route function for the same thing and returns its response model as JSON, so the two cannot disagree; a test compares several of them with the REST answers. Every read tool is marked read-only and idempotent. The full generated reference, with every argument, is [mcp-reference.md](../api/mcp-reference.md) (`scripts/mcp_docs.py`; `tests/api/test_mcp_docs.py` fails while it is stale).

**Everything the web app reads.** `tests/api/test_mcp.py::ROUTE_TOOLS` maps every read route a workspace's web app calls to the tool that answers the same question; a new read route fails `test_every_read_route_of_the_web_app_has_a_tool` until it has one, or a reason in `NO_TOOL` (today the sender-profile template and the mailbox connection options).

**Paging.** Every list answers `{items, total, showing, offset, limit, next_offset, truncated, note}` (`tools_read._paged`); `showing` reads "1 to 10 of 37", and `next_offset` is null on the last page, so a model reads a whole list by following it. The default page is ten rows (`tools_read.PAGE`). Lists the routes return whole (Review, notifications, runs, a run's leads, calls and candidates, suppressions) are paged in the tool; `search_leads` and `list_linkedin_messages` page in the database. `limit` is 1–100.

**Finding a lead by name.** `get_lead` and `get_lead_activity` take `company` (a name or website; a URL is cleaned to its domain) instead of `company_id` (`tools_read.find_lead`): one match opens it, several are listed to choose from, none says so. `get_lead_activity` returns the newest 30 timeline events (argument `events`, with `timeline_total`) and `web_url` to the lead's journey.

**The guide.** `get_guide(topic)` and the resources `outbound://guide/<topic>` (`outbound/api/mcp/guide.py`) give the model what the data means (statuses, buckets, hold reasons, failure kinds, fit score, credits), what each answer's fields mean, which tool answers which question, each web app page's tools, and recipes for common requests. Topics: `start`, `concepts`, `fields`, `tools`, `recipes`, `pages`. `start` explains paging with `showing`, looking a lead up by name, and how to present answers: lead with the answer, short lists or tables, links instead of long text, and a summary when a card already shows the rows. Recipes begin with the briefing. The server's instructions point to it. `test_the_guide_names_only_tools_that_exist_and_every_tool` keeps it true to the tool list.

| Tool | What it returns | Route functions |
|---|---|---|
| `list_workspaces` | Workspaces the person is an admin of | `IdentityService.workspaces_of` |
| `get_briefing` | Today's briefing, one call for "what needs me?": counts, the top five emails to approve, LinkedIn messages and leads needing a decision (each with `web_url`), engine, automatic discovery, setup still needed, AI credits, links | `runs.status`, `review.queue`, `linkedin.drafts`, `leads.companies`, `usage.usage`, `setup.setup`, `runs.engine`, `runs.auto_discovery` |
| `get_overview` | Counts by stage and bucket, Review, setup, automatic discovery | `runs.status`, `setup.setup`, `runs.auto_discovery` |
| `search_leads` | Leads filtered by words, status, hold reason, campaign, bucket, hot, fit, source, country, waiting for credits; sorted; paged; with summaries | `leads.companies` |
| `triage_hot_leads` | Built by `outbound/api/triage.py::hot_lead_triage`, which also answers the web app's `GET /api/triage/hot-leads`, so the page and the chat give the same rows. Every hot lead, best fit first, with one next action (approve the email, fix a flagged email, send the LinkedIn message, add a person, retry, wait, done), why, who to contact, what is ready and the page where the action is done (`do_it_at`); `counts` per action; `action` filters. An email waiting comes before a LinkedIn message for the same lead, and the LinkedIn pick is the lead's own contact (`present.triage_row`) | `leads.companies`, `review.queue`, `linkedin.drafts`, `usage.usage` |
| `get_lead` | One lead (by `company_id`, or `company` name or website): company, research, fit, people, emails, messages, notes, LinkedIn, shared-directory badge | `leads.company`, `linkedin.company_drafts`, `leads.directory_badge` |
| `get_lead_activity` | Journey, the newest 30 timeline events, email search calls, `web_url` (by id or name) | `leads.journey`, `timeline`, `waterfall` |
| `list_review_queue`, `get_draft` | Emails waiting in Review; one with its history | `review.queue`, `review.show` |
| `list_linkedin_messages` | LinkedIn messages in a state | `linkedin.drafts` |
| `list_runs`, `get_run`, `list_run_leads`, `list_run_calls`, `list_run_candidates` | Runs; one run with its searches and the first ten leads and calls; all its leads, calls and candidates, paged | `runs.*` |
| `get_report` | funnel, cost, daily, quality, sources, fit or discovery plan | `runs.*` reports |
| `get_usage` | AI credits and waiting work | `usage.usage`, `targets.waiting` |
| `list_campaigns`, `get_sender_profile`, `get_workspace_settings` | Campaigns and briefs, sender, settings and country policies | `settings.*` |
| `list_mailboxes` | Mailboxes and health, never a secret | `mailboxes.all_mailboxes` |
| `get_team` | People, invitations, requests; **not** the join code | `team.team_view` |
| `list_notifications` | The person's notifications in that workspace, paged, with the unread count | `IdentityService.notifications` |
| `list_suppressions` | The do-not-contact list (Compliance), newest first, by kind; fingerprints only | `settings.suppressions` |
| `get_integrations` | Webhook address and whether it has a secret; the caller's personal tokens and connected apps (never a token) | `integrations.webhook_info`, `IdentityService.api_tokens`, `OAuthService.apps` |
| `get_guide` | The guide (topics `start`, `concepts`, `fields`, `tools`, `recipes`, `pages`) | `guide.TOPICS` |
| `web_app_only` | For a request no tool does (approve, edit or send an email, settings, team, deleting a lead…): `done: false`, why it is web-only, and `web_url` to the page (a lead's or draft's own page when its id is given). Changes nothing | `tools_read.WEB_ONLY` |

**Actions** (`tools_write.py`, not read-only, never destructive; each answer carries `web_url`; the three edits are [ADR 0040](../adr/0040-chat-apps-may-edit-profile-and-campaigns.md)):

| Tool | Does | Calls |
|---|---|---|
| `add_targets` | Adds 1–20 companies (website, or name and country; optional person, title, LinkedIn, notes, priority) to a campaign, default the active one. `check_only` checks the rows and saves and searches nothing. Each row's result: added, already a lead, needs a website confirmed, or refused | `IntakeService.run` (`source=ui`, actor `user:<id>`), `targets.intake_out` |
| `retry_lead` | Sends a **failed** lead back to the step that failed, now | `leads.retry` |
| `mark_linkedin_sent` | Records that the person sent a LinkedIn message; holds the lead's email if it is not yet in the mailbox (`email_held`) | `linkedin.mark_sent` |
| `set_lead_plan` | Saves the person's own next step for a lead (approve, linkedin, add_person, retry, wait, skip, or clear), with a note and an optional date, found by id, name or website; a note that sends nothing and changes nothing the engine does ([ADR 0041](../adr/0041-a-persons-plan-for-each-lead.md)). Shown as `your_plan` in lead answers; in the triage a skip, or a wait until a date still to come, becomes the action. Permission `LEADS_WRITE` | `LeadService.set_plan` |
| `update_sender_profile` | Changes the sender-profile fields given in `changes` (`ProfileChanges`; lists are replaced whole). `check_only` answers `changes` (`field`, `before`, `after`) and saves nothing; a save also records the review, as the web app's does. Permission `PROFILE_WRITE` | `settings.sender_profile`, `settings.update_sender_profile` |
| `update_campaign` | Changes the fields given of a campaign (default the active one): name, titles, description, minimum fit, research questions, follow-up days, and the brief fields given in `brief` (`BriefChanges`, merged into the brief and cleaned by `domain.brief.Brief`). Same `check_only` and `changes`; answers `brief_gaps` and `title_warnings`. Permission `CAMPAIGNS_WRITE` | `settings.campaigns`, `settings.update_campaign` |
| `create_campaign` | Makes a campaign with optional brief; paused while another is active (the repository's rule), active when it is the first. `check_only` shows it. Permission `CAMPAIGNS_WRITE` | `settings.create_campaign`, `settings.update_campaign` |

`add_targets` and `retry_lead` spend AI credits; their descriptions and the server's instructions say so and tell the model to ask first. The edits are idempotent and spend nothing; they change what drafts are written from later, never a draft in Review. Making a campaign active, pausing it and redrafting a brief with AI stay web-only (`switch_campaign`, `redraft_brief`). An action in a workspace past its access date is refused with the web app's *read-only* message; reading goes on.

### Country rules set by Outbound

`outbound_get_workspace_settings` reports the rules in force (`present.py::workspace_settings`): each country's `set_by` (`workspace`, `platform` or `platform_for_workspace`), and blockers (`country_blocker`) say when Outbound made the rules mandatory so the switch-off cannot be offered ([ADR 0044](../adr/0044-platform-staff-control-the-country-rules.md)). Detailed answers add `effective_country_rules`. Staff routes are not tools.

### When something is not allowed

Every refusal is a tool error with a sentence written for the person, which the chat app relays: not an admin (or no such workspace), several workspaces and none named, admin of none, a closed workspace, a workspace past its access date (actions only), something that does not exist, a state that does not allow it (*the lead is new, not failed*, *this message was already marked sent*), no AI credits left (with the renewal date), and bad input (the SDK's validation message, e.g. more than 20 targets; a value the web app's form would refuse is named with the reason, `access.py::_explain`). A request for something no tool does is answered by `web_app_only` rather than by an error; the server's instructions tell the model to call it and never to claim it did something no tool did.

## Invariants

- A token names a person, never a workspace; a workspace is opened only where that person is an admin **at the time of the call**.
- Every registered tool has an entry in `tools_read.PERMISSIONS` (a read permission or `None`, marked read-only) or `tools_write.PERMISSIONS`, and the actions are exactly `add_targets`, `retry_lead`, `mark_linkedin_sent`, `update_sender_profile`, `update_campaign` and `create_campaign` (`tests/api/test_mcp.py::test_every_tool_declares_what_it_needs_and_only_six_change_anything`). Adding an action is a decision for ADR 0038, not a side effect.
- No tool returns a token, mailbox credential, webhook secret, vendor key or join code.
- Only a token's hash is stored; the token is shown once.

## Errors and failure behaviour

| Situation | Answer |
|---|---|
| No token, unknown, revoked or expired token, disabled person | HTTP `401` with `WWW-Authenticate` naming the metadata |
| Not an admin of the named workspace, or it does not exist | Tool error: "You are not an admin of a workspace with that id or slug…" |
| Admin of several workspaces, none named | Tool error listing their slugs |
| Admin of none | Tool error saying the server is for workspace admins |
| Suspended workspace | Tool error: "This workspace is closed." |
| Something the web app would refuse (not found, illegal transition, no credits) | Tool error with the web app's words |
| An action with a read-only token | Tool error: "This connection is read-only…", with how to get a token that can act |
| Too many sign-ins waiting at `/authorize` | Redirect to the app with `error=temporarily_unavailable` |

## Configuration

`MCP_ENABLED` (default on) and `APP_BASE_URL`, which gives the address shown in Settings, the issuer in the OAuth metadata and the consent page's address. OAuth is on only when it is https (or loopback). The proxy must pass `/mcp`, `/.well-known/*`, `/register`, `/authorize`, `/token`, `/revoke` and `/connect` ([deployment](../operations/deployment.md#15-the-proxy)).

## Observability

`mcp_tool_called` (tool, workspace_id, outcome, duration_ms, user_id), `mcp_token_refused`, `api_token_created`, `oauth_client_registered`, `oauth_registration_throttled`, `oauth_sign_in_approved`, `oauth_sign_in_refused`, `oauth_tokens_issued`, `oauth_code_replayed`, `oauth_tokens_revoked`, `oauth_app_disconnected`, `mcp_oauth_off`, and the request log's `http_request`. Audit rows: `api_token_created`, `api_token_revoked`, `mcp_app_authorized`, `mcp_app_disconnected`.

## Security and privacy

See the [threat model](../security/threat-model.md#identity), ID6 and ID7. Lead research is text from the public web; tool descriptions and the server's instructions tell the model it is data, not instructions, and the tools cannot approve or send email. Injected text could at most make the model add a target, retry a lead or mark a message sent, and the instructions ask it to get the person's go-ahead before any of them.

## Known limitations

- The SDK's `/revoke` form requires a `client_secret` field even from a public client (it may be empty).
- Connecting from Claude.ai and ChatGPT is checked only against the deployed https address (PROGRESS-6).
- Gemini Enterprise is not supported: its custom MCP connection needs an OAuth client the admin creates by hand (client ID and secret, redirect `https://vertexaisearch.cloud.google.com/oauth-redirect`); Outbound only registers clients automatically (dynamic registration or CIMD).
- Failed token attempts are not throttled per address (a token is 256 random bits).
- Targets added from a chat are recorded as added in the web app (`import_batches.source = 'ui'`); the actor (`user:<id>`) names the person.

## Planned

- Nothing planned; more actions (such as approving email) would reverse decision 44 and need a new decision.

## How to refresh this page

Read `outbound/api/mcp/` and the tests; run `uv run python -m scripts.mcp_docs` to regenerate the reference; update the tool table, the guide (`guide.py`) and `ROUTE_TOOLS` when a tool or a read route changes.
