---
type: how-to
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-02 (e7f5e96)
applies_to: Phase 6
---

# A chat app shows old tools, keeps reconnecting, or says a tool is gone

| | |
|---|---|
| **Severity** | SEV-3 (see [incident response](../incident-response.md)) |
| **Impact** | Workspace admins cannot use Outbound from their chat app (Claude, ChatGPT, Cursor, Claude Code). The web app, the worker and email are not affected; nothing is sent from a chat. |
| **Signals** | The chat app answers "Outbound has no tool named …: it was renamed or removed in an update"; it does not list a tool that the [MCP reference](../../api/mcp-reference.md) has; it reconnects again and again; `http_request` WARNING lines with `path: /mcp` and `status: 404` on most calls, not only on the first call after a deploy; `mcp_token_refused` |
| **Related** | [ADR 0039](../../adr/0039-mcp-sessions-so-apps-refetch-tools.md), [R-59](../../tech-debt-and-risks.md#r-59--p3--mcp-sessions-live-in-the-api-processs-memory-so-the-api-must-stay-one-process--open), [MCP server LLD](../../lld/mcp-server.md), [deployment](../deployment.md) (the proxy) |

On the VM, set up the usual alias first:

```bash
cd /opt/outbound/current && export RELEASE=$(basename "$(readlink /opt/outbound/current)")
alias oc='docker compose -p outbound -f deploy/compose.yml'
```

## 1. Confirm

```bash
oc logs --since 1h api | grep '"/mcp"' | grep -oE '"(method|status)": "?[A-Z0-9]+' | sort | uniq -c
oc logs --since 1h api | grep -E '"mcp_(token_refused|tool_error|oauth_off)"' | tail
oc ps api                                   # one api container
```

| Pattern | Cause |
|---|---|
| One 404 per app soon after a deploy, then 200s | Normal: the deploy ended the app's session, and the app started a new one and fetched the current tools ([ADR 0039](../../adr/0039-mcp-sessions-so-apps-refetch-tools.md)). Nothing to do |
| The app says a tool "was renamed or removed in an update" | The app kept its old tool list and ignored the 404. Most apps reconnect on their own; this one did not |
| 404s on most calls, long after a deploy | Sessions are lost between calls: more than one API process serves `/mcp` (a second `api` container, uvicorn `--workers`), or the proxy drops the `Mcp-Session-Id` header or does not pass `GET`/`DELETE` |
| `mcp_token_refused` | Not this page's problem: the token is expired, revoked or for a person who is no longer an admin. The person makes a new token, or signs the app in again, in Settings → Integrations |
| `mcp_oauth_off` at start | `APP_BASE_URL` is not https, so Claude.ai and ChatGPT cannot sign in ([deployment](../deployment.md)) |

## 2. Contain

—

## 3. Fix

- **A stale app:** tell the person to reconnect the Outbound connector, or restart the chat app (Claude Code: `/mcp` and reconnect). The answer they got already says so. The [user manual, 5.12](../../../USER_MANUAL.md) has the same advice.
- **Sessions lost between calls:** run exactly one API process (`oc ps api` shows one; do not add `--workers` to `outbound serve`), and make the proxy pass every method and header on `/mcp` untouched. `deploy/nginx.conf.example` and `deploy/Caddyfile.example` already do. Running several API processes needs sticky routing on `Mcp-Session-Id` first ([R-59](../../tech-debt-and-risks.md#r-59--p3--mcp-sessions-live-in-the-api-processs-memory-so-the-api-must-stay-one-process--open)).

## 4. Verify

The app lists the tools in the [MCP reference](../../api/mcp-reference.md) and answers "list my workspaces"; `/mcp` lines are 200s, with at most one 404 per app after a deploy.

## 5. Follow up

If an app keeps its old list even after a 404, note the app and its version in [R-59](../../tech-debt-and-risks.md#r-59--p3--mcp-sessions-live-in-the-api-processs-memory-so-the-api-must-stay-one-process--open).
