/** Settings → Integrations: chat apps over MCP, and the address and secret other systems use
 * to push leads in. */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";
import { client, ok } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import { ago } from "../lib/format";
import { useSay } from "../lib/words";
import { ConnectGuide, FIRST_QUESTIONS, SEEKER_QUESTIONS, type ChatApp } from "../ui/ConnectGuide";
import { Button, Callout, Card, Checkbox, Confirm, Field, Input, Problem, QueryState, Select } from "../ui/compat";

export function Integrations() {
  const say = useSay();
  const { workspace } = useCurrent();
  const admin = workspace.role === "admin" && !isViewing(workspace);
  const info = useQuery({ queryKey: ["webhook"], queryFn: () => ok(client.GET("/api/integrations/webhook")), enabled: admin });
  const [asking, setAsking] = useState(false);
  const [shown, setShown] = useState<string | null>(null);
  const rotate = useMutation({
    mutationFn: () => ok(client.POST("/api/integrations/webhook/rotate")),
    onSuccess: (made) => {
      setShown(made.secret);
      setAsking(false);
      void info.refetch();
    },
  });
  if (!admin) return <Callout>Only workspace admins manage integrations.</Callout>;
  const url = `${window.location.origin}${info.data?.path ?? ""}`;
  return (
    <div className="space-y-5">
    <ChatApps />
    <Card tour="integrations-webhook" title="Intake webhook" subtitle={say("Let a CRM, a form or a script add targets here. Requests are signed, so nothing else can.", "Let a form or a script add companies here. Requests are signed, so nothing else can.")}>
      <QueryState query={info}>
        {(data) => {
          const url = `${window.location.origin}${data.path}`;
          return (
            <div className="space-y-4 text-body">
              <div>
                <div className="mb-1 text-small font-medium">Send a POST to</div>
                <div className="flex items-center gap-2">
                  <code className="min-w-0 flex-1 break-all rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 font-mono text-small">{url}</code>
                  <Button variant="secondary" size="sm" onClick={() => void navigator.clipboard?.writeText(url)} aria-label="Copy the address">
                    <Copy className="size-3.5" aria-hidden />
                  </Button>
                </div>
              </div>
              {shown && (
                <Callout tone="attention" title="Your signing secret. Copy it now: it is not shown again.">
                  <code className="mt-1 block break-all font-mono text-small">{shown}</code>
                </Callout>
              )}
              <Signing />
              <div className="flex items-center gap-3">
                <Button variant={data.configured ? "secondary" : "primary"} busy={rotate.isPending} onClick={() => (data.configured ? setAsking(true) : rotate.mutate())}>
                  {data.configured ? "Make a new secret" : "Turn the webhook on"}
                </Button>
                <span className="text-small text-muted">{data.configured ? "A secret is set." : "Off until you make a secret."}</span>
              </div>
              <Problem error={rotate.error} />
            </div>
          );
        }}
      </QueryState>
      {asking && (
        <Confirm title="Make a new secret?" confirmLabel="Make a new secret" busy={rotate.isPending} error={rotate.error} onClose={() => setAsking(false)} onConfirm={() => rotate.mutate()}>
          The old secret stops working at once. Update every system that sends here with the new one.
        </Confirm>
      )}
    </Card>
    <BodyFormat />
    <BodyExample url={url} />
    </div>
  );
}

const LIFETIMES: [string, string][] = [
  ["90", "90 days"],
  ["30", "30 days"],
  ["365", "A year"],
  ["", "Until I revoke it"],
];

const WAIT_MS = 10 * 60_000; // stop waiting for a chat app after ten minutes

/** The MCP server: an address and personal tokens, so a chat app can read this workspace. */
function ChatApps() {
  const say = useSay();
  const [watch, setWatch] = useState<{ since: number; apps: string[] } | null>(null);
  const [connected, setConnected] = useState<string | null>(null);
  const [notSeen, setNotSeen] = useState(false);
  const [app, setApp] = useState<ChatApp>("claude");
  // While waiting for a chat app to connect, look every few seconds.
  const mcp = useQuery({ queryKey: ["mcp"], queryFn: () => ok(client.GET("/api/integrations/mcp")), refetchInterval: watch ? 3000 : false });
  useEffect(() => {
    if (!watch || !mcp.data) return;
    const since = watch.since - 60_000; // the server's clock may differ a little from this one
    const used = (at?: string | null) => Boolean(at && Date.parse(at) > since);
    const fresh = mcp.data.apps.find((a) => !watch.apps.includes(a.client_id) || used(a.last_used_at)) ?? mcp.data.tokens.find((t) => used(t.last_used_at));
    if (fresh) {
      setConnected(fresh.name);
      setWatch(null);
    } else if (Date.now() - watch.since > WAIT_MS) {
      setNotSeen(true);
      setWatch(null);
    }
  }, [mcp.data, watch]);
  const startWatching = () => {
    setConnected(null);
    setNotSeen(false);
    setWatch({ since: Date.now(), apps: (mcp.data?.apps ?? []).map((a) => a.client_id) });
  };
  const [name, setName] = useState("");
  const [days, setDays] = useState("90");
  const [readOnly, setReadOnly] = useState(false);
  const [made, setMade] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<{ id: string; name: string } | null>(null);
  const [disconnecting, setDisconnecting] = useState<{ id: string; name: string } | null>(null);
  const create = useMutation({
    mutationFn: () =>
      ok(client.POST("/api/integrations/mcp/tokens", { body: { name: name.trim(), expires_in_days: days ? Number(days) : null, read_only: readOnly } })),
    onSuccess: (answer) => {
      setMade(answer.token);
      setName("");
      setReadOnly(false);
      void mcp.refetch();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => ok(client.DELETE("/api/integrations/mcp/tokens/{token_id}", { params: { path: { token_id: id } } })),
    onSuccess: () => {
      setRevoking(null);
      void mcp.refetch();
    },
  });
  const disconnect = useMutation({
    mutationFn: (id: string) => ok(client.DELETE("/api/integrations/mcp/apps/{client_id}", { params: { path: { client_id: id } } })),
    onSuccess: () => {
      setDisconnecting(null);
      void mcp.refetch();
    },
  });
  return (
    <Card
      tour="integrations-mcp"
      title="Chat apps (MCP)"
      subtitle={say("Ask about your leads, drafts, runs and credits from Claude, ChatGPT, Cursor or another chat app. It reaches only the workspaces you are an admin of. It can read everything here, add companies, retry a failed lead and mark a LinkedIn message sent, but it cannot approve or send an email.", "Ask about your companies, notes, runs and credits from Claude, ChatGPT, Cursor or another chat app. It reaches only the workspaces you are an admin of. It can read everything here, add companies, retry a failed company and mark a LinkedIn message sent, but it cannot approve or send a note.")}
    >
      <QueryState query={mcp}>
        {(data) => (
          <div className="space-y-4 text-body">
            {!data.enabled && <Callout tone="attention">The MCP server is turned off on this server.</Callout>}
            <div>
              <div className="mb-1 text-small font-medium">Server address</div>
              <div className="flex items-center gap-2">
                <code className="min-w-0 flex-1 break-all rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 font-mono text-small">{data.url}</code>
                <Button variant="secondary" size="sm" onClick={() => void navigator.clipboard?.writeText(data.url)} aria-label="Copy the server address">
                  <Copy className="size-3.5" aria-hidden />
                </Button>
              </div>
            </div>
            <div data-tour="integrations-connect">
              <div className="mb-2 text-small font-medium">Connect your chat app</div>
              <ConnectGuide url={data.url} oauth={data.oauth} app={app} onApp={setApp} tokenHint="make one under Personal tokens below" />
            </div>
            {connected ? (
              <Callout tone="good" title={`Connected: ${connected}`}>
                Ask it something, for example: {say(FIRST_QUESTIONS, SEEKER_QUESTIONS).map((q, i) => <span key={q}>{i ? " · " : ""}<em>“{q}”</em></span>)}. Claude and others also list ready-made starters such as <em>Daily briefing</em>.
              </Callout>
            ) : watch ? (
              <Callout tone="info" title="Waiting for your chat app…">
                <span className="flex flex-wrap items-center gap-3">
                  Finish the steps above; this changes to <em>Connected</em> as soon as the app reaches Outbound.
                  <Button variant="secondary" size="sm" onClick={() => setWatch(null)}>Stop waiting</Button>
                </span>
              </Callout>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <Button variant="secondary" onClick={startWatching} data-testid="mcp-watch">I've added it: check the connection</Button>
                {notSeen && (
                  <span className="text-small text-muted">
                    Not seen yet. Check that the address is exactly the one above, that you pressed <em>Approve</em> on Outbound's page, and that you are an admin of this workspace. Then ask the app a question and check again.
                  </span>
                )}
              </div>
            )}
            {data.apps.length > 0 && (
              <div>
                <div className="mb-1 text-small font-medium">Connected apps</div>
                <ul className="divide-y divide-line rounded-lg border border-line">
                  {data.apps.map((app) => (
                    <li key={app.client_id} className="flex flex-wrap items-center gap-3 px-3 py-2 text-small">
                      <span className="min-w-0 flex-1 font-medium">{app.name}</span>
                      <span className="text-muted">{app.read_only ? "Read only" : "Read and act"}</span>
                      <span className="text-muted">Connected {ago(app.connected_at)}</span>
                      <span className="text-muted">{app.last_used_at ? `Last used ${ago(app.last_used_at)}` : "Not used yet"}</span>
                      <Button variant="secondary" size="sm" onClick={() => setDisconnecting({ id: app.client_id, name: app.name })}>
                        Disconnect
                      </Button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <div className="text-small font-medium">Personal tokens, for Claude Code, Cursor and scripts</div>
            {made && (
              <Callout tone="attention" title="Your token. Copy it now: it is not shown again.">
                <code className="mt-1 block break-all font-mono text-small">{made}</code>
                <div className="mt-3 space-y-3">
                  <div>
                    <div className="mb-1 text-small font-medium">Claude Code</div>
                    <CodeBlock label="Claude Code command" text={`claude mcp add --transport http outbound ${data.url} --header "Authorization: Bearer ${made}"`} />
                  </div>
                  <div>
                    <div className="mb-1 text-small font-medium">Cursor, VS Code and other apps that take a JSON config</div>
                    <CodeBlock label="MCP JSON config" text={JSON.stringify({ mcpServers: { outbound: { url: data.url, headers: { Authorization: `Bearer ${made}` } } } }, null, 2)} />
                  </div>
                </div>
              </Callout>
            )}
            <form
              className="flex flex-wrap items-end gap-3"
              onSubmit={(event) => {
                event.preventDefault();
                if (name.trim()) create.mutate();
              }}
            >
              <Field label="Name" hint="Which app or computer it is for." className="min-w-48 flex-1">
                <Input value={name} maxLength={100} placeholder="Claude Code on my laptop" onChange={(e) => setName(e.target.value)} />
              </Field>
              <Field label="Lasts">
                <Select value={days} onChange={(e) => setDays(e.target.value)}>
                  {LIFETIMES.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Button type="submit" busy={create.isPending} disabled={!name.trim()}>
                Make a token
              </Button>
              <div className="basis-full">
                <Checkbox label="Read only" hint={say("The app can read everything but change nothing: no adding companies, retrying leads, marking LinkedIn messages sent or editing the profile and campaigns.", "The app can read everything but change nothing: no adding companies, retrying them, marking LinkedIn messages sent or editing your profile and job search.")} checked={readOnly} onChange={setReadOnly} />
              </div>
            </form>
            <Problem error={create.error} />
            {data.tokens.length > 0 && (
              <div className="overflow-x-auto rounded-lg border border-line">
                <table className="w-full text-small">
                  <thead className="bg-surface-2 text-left text-muted">
                    <tr>
                      <th className="px-3 py-1.5 font-medium">Name</th>
                      <th className="px-3 py-1.5 font-medium">Ends in</th>
                      <th className="px-3 py-1.5 font-medium">Can</th>
                      <th className="px-3 py-1.5 font-medium">Made</th>
                      <th className="px-3 py-1.5 font-medium">Last used</th>
                      <th className="px-3 py-1.5 font-medium">Expires</th>
                      <th className="px-3 py-1.5" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {data.tokens.map((token) => (
                      <tr key={token.id}>
                        <td className="px-3 py-1.5">{token.name}</td>
                        <td className="px-3 py-1.5 font-mono">…{token.last4}</td>
                        <td className="px-3 py-1.5 text-muted">{token.read_only ? "Read only" : "Read and act"}</td>
                        <td className="px-3 py-1.5 text-muted">{ago(token.created_at)}</td>
                        <td className="px-3 py-1.5 text-muted">{token.last_used_at ? ago(token.last_used_at) : "Never"}</td>
                        <td className="px-3 py-1.5 text-muted">{token.expires_at ? new Date(token.expires_at).toLocaleDateString() : "Never"}</td>
                        <td className="px-3 py-1.5 text-right">
                          <Button variant="secondary" size="sm" onClick={() => setRevoking({ id: token.id, name: token.name })}>
                            Revoke
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="text-small text-muted">
              A token is yours, not the workspace's: it reaches every workspace you are an admin of, and stops working if you stop being one. Changing your password revokes all of them.
            </p>
          </div>
        )}
      </QueryState>
      {revoking && (
        <Confirm
          title={`Revoke “${revoking.name}”?`}
          confirmLabel="Revoke"
          busy={revoke.isPending}
          error={revoke.error}
          onClose={() => setRevoking(null)}
          onConfirm={() => revoke.mutate(revoking.id)}
        >
          A chat app using this token is refused from its next question.
        </Confirm>
      )}
      {disconnecting && (
        <Confirm
          title={`Disconnect “${disconnecting.name}”?`}
          confirmLabel="Disconnect"
          busy={disconnect.isPending}
          error={disconnect.error}
          onClose={() => setDisconnecting(null)}
          onConfirm={() => disconnect.mutate(disconnecting.id)}
        >
          The app is signed out and refused from its next question. You can connect it again from the app.
        </Confirm>
      )}
    </Card>
  );
}

/** Text in a box with a one-click copy, for things people paste into other systems. */
function CodeBlock({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="relative">
      <pre aria-label={label} className="overflow-x-auto rounded-lg border border-line bg-surface-2 p-3 pr-12 font-mono text-small leading-relaxed">
        {text}
      </pre>
      <Button
        variant="secondary"
        size="sm"
        className="absolute right-2 top-2"
        aria-label={`Copy ${label}`}
        onClick={() => {
          void navigator.clipboard?.writeText(text);
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1500);
        }}
      >
        {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
      </Button>
    </div>
  );
}

function Signing() {
  return (
    <p className="text-small text-muted">
      Send the body as JSON with two headers: <code className="font-mono">X-Timestamp</code> (the time in seconds) and <code className="font-mono">X-Signature</code>, which is <code className="font-mono">sha256=</code> followed by the HMAC-SHA256 of <code className="font-mono">timestamp.body</code> made with your secret. A request more than five minutes old is refused. The body is described and shown below.
    </p>
  );
}

const SINGLE = `{
  "event_id": "<a unique id for this event>",
  "website": "<company website or domain>",
  "company": "<company name>",
  "country": "<country, for example UK or GB>",
  "person": "<full name of someone to write to>",
  "title": "<their job title>",
  "email": "<their work email>",
  "linkedin": "<their LinkedIn profile address>",
  "notes": "<anything worth knowing>",
  "priority": 0
}`;

const MANY = `{
  "event_id": "<a unique id for this event>",
  "targets": [
    { "website": "<...>", "company": "<...>", "country": "<...>" },
    { "website": "<...>", "person": "<...>", "email": "<...>" }
  ]
}`;

/** The field, when it is needed, what it is, and what a job seeker reads instead. */
const FIELDS: [string, string, string, string?][] = [
  ["event_id", "Always", "Any text, unique per event. Sending the same one again changes nothing, so a retry is safe."],
  ["website", "One of website, company or email", "The company's website or domain, for example acme.com."],
  ["company", "One of website, company or email", "The company's name. Without a website, it is looked up for you."],
  ["email", "Optional", "A person's work email. Its domain can stand in for the website."],
  ["person", "Optional", "A full name. This person is tried first when the email is written.", "A full name. This person is tried first when the note is written."],
  ["title", "Optional", "Their job title."],
  ["linkedin", "Optional", "Their LinkedIn profile address."],
  ["country", "Optional", "Name or code, for example UK, GB or Germany. Decides the country rule."],
  ["notes", "Optional", "Context the writer may use."],
  ["priority", "Optional", "A number; higher goes first."],
  ["targets", "Instead of the fields above", "A list of up to 200 leads, each with the same fields. One event_id covers the whole list.", "A list of up to 200 companies, each with the same fields. One event_id covers the whole list."],
];

function BodyFormat() {
  const say = useSay();
  return (
    <Card tour="integrations-format" title="Request body" subtitle="The JSON your system sends. Copy either shape as a starting point.">
      <div className="space-y-4 text-body">
        <div>
          <div className="mb-1 text-small font-medium">{say("One target", "One company")}</div>
          <CodeBlock label="one-target body" text={SINGLE} />
        </div>
        <div>
          <div className="mb-1 text-small font-medium">{say("Several leads in one request", "Several companies in one request")}</div>
          <CodeBlock label="several-targets body" text={MANY} />
        </div>
        <div className="relative overflow-x-auto rounded-lg border border-line">
          <table className="w-full text-small">
            <thead className="bg-surface-2 text-left text-muted">
              <tr>
                <th className="px-3 py-1.5 font-medium">Field</th>
                <th className="px-3 py-1.5 font-medium">When</th>
                <th className="px-3 py-1.5 font-medium">What it is</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {FIELDS.map(([field, when, what, seekerWhat]) => (
                <tr key={field} className="align-top">
                  <td className="px-3 py-1.5 font-mono">{field}</td>
                  <td className="px-3 py-1.5 text-muted">{when}</td>
                  <td className="px-3 py-1.5">{say(what, seekerWhat ?? what)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-small text-muted">The answer lists each {say("lead as accepted, merged into a lead", "company as accepted, merged into one")} you already have, or refused, with the reason.</p>
      </div>
    </Card>
  );
}

function BodyExample({ url }: { url: string }) {
  const body = `{
  "event_id": "crm-2026-10-27-0001",
  "targets": [
    {
      "website": "northwind-energy.co.uk",
      "company": "Northwind Energy",
      "country": "UK",
      "person": "Priya Shah",
      "title": "Head of Trading",
      "notes": "Met at the grid forecasting meetup"
    },
    {
      "website": "sunvale.de",
      "company": "Sunvale GmbH",
      "country": "Germany"
    }
  ]
}`;
  const curl = `BODY='${body.replace(/\s*\n\s*/g, " ")}'
TS=$(date +%s)
SIG=$(printf '%s.%s' "$TS" "$BODY" | openssl dgst -sha256 -hmac "$WEBHOOK_SECRET" | sed 's/^.* //')

curl -X POST '${url}' \\
  -H 'Content-Type: application/json' \\
  -H "X-Timestamp: $TS" \\
  -H "X-Signature: sha256=$SIG" \\
  --data "$BODY"`;
  const answer = `{
  "duplicate": false,
  "batch_id": "01a17...",
  "rows": [
    { "status": "accepted", "domain": "northwind-energy.co.uk", "reason": null },
    { "status": "accepted", "domain": "sunvale.de", "reason": null }
  ]
}`;
  return (
    <Card tour="integrations-example" title="Example" subtitle="A complete request you can run from a terminal, after setting WEBHOOK_SECRET to your secret.">
      <div className="space-y-4 text-body">
        <div>
          <div className="mb-1 text-small font-medium">Body</div>
          <CodeBlock label="example body" text={body} />
        </div>
        <div>
          <div className="mb-1 text-small font-medium">Sending it with curl (signed)</div>
          <CodeBlock label="example curl command" text={curl} />
        </div>
        <div>
          <div className="mb-1 text-small font-medium">What comes back</div>
          <CodeBlock label="example answer" text={answer} />
        </div>
      </div>
    </Card>
  );
}
