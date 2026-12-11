/** Settings → Chat apps (connect, what an app may do, connected apps) and API tokens (for tools that cannot sign in). */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, Copy, ExternalLink, Eye, MessageSquare, PencilLine, ShieldCheck, X, type LucideIcon } from "lucide-react";
import { Children, Fragment, isValidElement, useEffect, useState, type ReactNode } from "react";
import { client, ok } from "../../api/client";
import { CHAT_TAB_SEEN_KEY, setFlag } from "../../lib/chatApps";
import { cx } from "../../lib/cx";
import { ago } from "../../lib/format";
import { useSay } from "../../lib/words";
import { a } from "../../mode/dictionary";
import { inSentence } from "../finding/common";
import { useMode } from "../../mode/ModeContext";
import { Block, Button, buttonClass, ErrorState } from "../../ui/core";
import { Field, Input, Segmented, Select, Switch } from "../../ui/form";
import { StatusBadge } from "../../ui/badges";
import { Notice } from "../../ui/Notice";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { poll as pollLive } from "../../lib/poll";
import { AdminOnly, CopyBox, Details, Panel, Problem, Rows, useAdmin, useViewing } from "./parts";

type ChatApp = "claude" | "chatgpt" | "gemini" | "claude-code" | "gemini-cli" | "cursor" | "vscode" | "other";
const APPS: readonly { value: ChatApp; label: string }[] = [
  { value: "claude", label: "Claude" },
  { value: "chatgpt", label: "ChatGPT" },
  { value: "gemini", label: "Gemini" },
  { value: "claude-code", label: "Claude Code" },
  { value: "gemini-cli", label: "Gemini CLI" },
  { value: "cursor", label: "Cursor" },
  { value: "vscode", label: "VS Code" },
  { value: "other", label: "Other" },
];

const cursorLink = (url: string) => `cursor://anysphere.cursor-deeplink/mcp/install?name=outbound&config=${encodeURIComponent(btoa(JSON.stringify({ url })))}`;
const vscodeLink = (url: string) => `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: "outbound", type: "http", url }))}`;
const WAIT_MS = 10 * 60_000;

const useMcp = (enabled: boolean, poll = false) => useQuery({ queryKey: ["mcp"], queryFn: () => ok(client.GET("/api/integrations/mcp")), enabled, ...(poll ? pollLive.live : { refetchInterval: false }) });

const FIRST_QUESTIONS = ["Give me my Outbound daily briefing", "What's waiting for me?", "How many AI credits are left?"];
const SEEKER_QUESTIONS = ["Give me my Outbound daily briefing", "What's waiting for me?", "Show me my best matches"];

/**
 * Questions to try once an app is connected. Each is one the tools answer: the briefing
 * (outbound_get_briefing), the hot-lead triage (outbound_triage_hot_leads) and one lead's story
 * (outbound_get_lead_activity, found by name). The company is made up: it shows the shape.
 */
const TRY_QUESTIONS = ["What needs me today?", "Go through my hot leads and tell me what to do next for each.", "Why did Northwind Freight stop, and what can I do about it?"];
const TRY_SEEKER_QUESTIONS = ["What needs me today?", "Go through my best matches and tell me what to do next for each.", "Why did Northwind Labs stop, and what can I do about it?"];

export function ChatAppsTab() {
  const admin = useAdmin();
  const viewing = useViewing();
  const say = useSay();
  const { words } = useMode();
  const toast = useToast();
  const [app, setApp] = useState<ChatApp>("claude");
  const [watch, setWatch] = useState<{ since: number; ids: string[] } | null>(null);
  const [connected, setConnected] = useState<string | null>(null);
  const [notSeen, setNotSeen] = useState(false);
  const [leaving, setLeaving] = useState<{ id: string; name: string } | null>(null);
  const mcp = useMcp(admin && !viewing, watch !== null);
  const refetch = mcp.refetch;
  // Opening this page retires the "New" labels that point at it.
  useEffect(() => {
    if (admin && !viewing) setFlag(CHAT_TAB_SEEN_KEY);
  }, [admin, viewing]);
  useEffect(() => {
    if (!watch || !mcp.data) return;
    const since = watch.since - 60_000; // the server's clock may differ a little from this one
    const used = (at?: string | null) => Boolean(at && Date.parse(at) > since);
    const fresh = mcp.data.apps.find((a) => !watch.ids.includes(a.client_id) || used(a.last_used_at)) ?? mcp.data.tokens.find((t) => used(t.last_used_at));
    if (fresh) {
      setConnected(fresh.name);
      setWatch(null);
    } else if (Date.now() - watch.since > WAIT_MS) {
      setNotSeen(true);
      setWatch(null);
    }
  }, [mcp.data, watch]);
  const disconnect = useMutation({
    mutationFn: (id: string) => ok(client.DELETE("/api/integrations/mcp/apps/{client_id}", { params: { path: { client_id: id } } })),
    onSuccess: () => {
      setLeaving(null);
      void refetch();
      toast({ message: "App disconnected." });
    },
  });

  if (!admin || viewing) return <AdminOnly what="connect chat apps" />;
  if (mcp.isError) return <ErrorState onRetry={() => void mcp.refetch()} />;
  if (!mcp.data)
    return (
      <div className="space-y-4">
        <Block className="h-72" />
        <Block className="h-32" />
      </div>
    );
  const data = mcp.data;
  const thing = say("accounts", "companies");
  // The last time any chat app or token of this person reached Outbound: the only "activity" the server records.
  const lastUsed = [...data.apps.map((a) => a.last_used_at), ...data.tokens.map((t) => t.last_used_at)].filter((x): x is string => Boolean(x)).sort().at(-1);
  // The app connected most recently names the banner and the questions to try.
  const newest = [...data.apps].sort((x, y) => x.connected_at.localeCompare(y.connected_at)).at(-1);
  return (
    <>
      {!data.enabled && <Notice tone="warn" title="Chat apps are turned off on this server" />}
      {newest && (
        <>
          <Notice tone="good" title={`${newest.name} is connected`}>
            {newest.read_only ? "It can read your workspace and change nothing." : "It can read your workspace and make the changes you ask for. Approving and sending stay here."}
          </Notice>
          <Panel title={`Try these in ${newest.name}`} subtitle="Copy a question and paste it into a new chat.">
            <TryQuestions questions={say(TRY_QUESTIONS, TRY_SEEKER_QUESTIONS)} />
          </Panel>
        </>
      )}
      <Panel
        title={
          <span className="inline-flex flex-wrap items-center gap-2">
            Connect a chat app
            <span className="inline-flex min-h-6 items-center gap-1 rounded-full border border-line px-2.5 text-label font-semibold text-ink-2">
              <ShieldCheck className="size-3.5" aria-hidden /> Admin only
            </span>
          </span>
        }
        subtitle={`Ask about your ${thing}, drafts, searches and credits from any app that speaks MCP.`}
        actions={<Segmented label="Your chat app" value={app} options={APPS} onChange={setApp} />}
      >
        <div className="space-y-4">
          <ol className="space-y-3 text-body text-ink">{numbered(steps(app, data.url, data.oauth))}</ol>
          <AddressCopy url={data.url} />
          <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
            {connected && !newest ? (
              <Notice tone="good" title={`Connected: ${connected}`} className="w-full">
                Ask it something, for example: {say(FIRST_QUESTIONS, SEEKER_QUESTIONS).map((q, i) => <span key={q}>{i ? " · " : ""}<em>“{q}”</em></span>)}.
              </Notice>
            ) : watch ? (
              <Notice tone="info" title="Waiting for your chat app…" className="w-full" action={<Button variant="secondary" size="sm" onClick={() => setWatch(null)}>Stop waiting</Button>}>
                Finish the steps above. This changes to Connected as soon as the app reaches Outbound.
              </Notice>
            ) : (
              <>
                <span className="min-w-0 flex-1 basis-56 text-small text-ink-2">{lastUsed ? `Last used from a chat app ${ago(lastUsed)}` : "No chat app has reached Outbound yet."}</span>
                {lastUsed && <StatusBadge kind="pass" label="Connected" />}
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setConnected(null);
                    setNotSeen(false);
                    setWatch({ since: Date.now(), ids: data.apps.map((a) => a.client_id) });
                  }}
                >
                  Check the connection
                </Button>
                {notSeen && <span className="w-full text-small text-muted">Not seen yet. Check the address is exactly the one above, that you pressed Approve on Outbound's page, and that you are an admin here. Then ask the app a question and check again.</span>}
              </>
            )}
          </div>
        </div>
      </Panel>

      <Panel title="What a connected app can do" subtitle="An app reaches every workspace its person is an admin of.">
        <div className="grid gap-4 md:grid-cols-2">
          <Can title="Read" icon={Eye} items={[`${say("Accounts", "Companies")}, drafts and LinkedIn messages`, "Searches, reports and AI credits", "Sender profile, settings, mailboxes and team", "Do-not-contact list (as fingerprints, never addresses)"]} />
          <Can
            title="Change"
            icon={PencilLine}
            items={[`Add ${say("accounts", "companies")} (up to 20 at once)`, `Retry a failed ${say("account", "company")}`, "Mark a LinkedIn message sent", "Edit the sender profile", `Edit or create ${a(inSentence(words.criteria))}`, `Save your own plan for a ${say("account", "company")}`]}
          />
        </div>
        <p className="mt-4 flex items-start gap-2 text-small text-ink-2">
          <X className="mt-0.5 size-4 shrink-0 text-error" aria-hidden />
          <span>
            <strong className="font-semibold text-ink">Never:</strong> approve or send {say("an email", "a note")}; change mailboxes, people, billing or the do-not-contact list; see a password, token or secret.
          </span>
        </p>
        <div className="mt-4 border-t border-line pt-4">
          <div className="text-body font-semibold text-ink">Read only</div>
          <p className="mt-0.5 text-small text-muted">Chosen per app: when an app asks to connect, Outbound's approval page lets you pick Read only. A read-only app can read everything and change nothing.</p>
        </div>
      </Panel>

      <Panel title="Connected apps" subtitle="Disconnecting signs the app out at once. You can connect it again from the app.">
        {data.apps.length === 0 ? (
          <p className="text-body text-muted">No app is connected yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {data.apps.map((a) => (
              <li key={a.client_id} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
                <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-lg bg-surface-2 text-ink-2" aria-hidden>
                  <MessageSquare className="size-5" />
                </span>
                <div className="min-w-0 flex-1 basis-48 text-body text-ink">
                  <span className="font-semibold">{a.name}</span>
                  <span className="text-ink-2"> · {a.read_only ? "Read only" : "Read and change"} · connected {ago(a.connected_at)} · {a.last_used_at ? `last used ${ago(a.last_used_at)}` : "not used yet"}</span>
                </div>
                <Button variant="danger" size="sm" onClick={() => setLeaving({ id: a.client_id, name: a.name })}>
                  Disconnect
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Panel>
      <ConfirmDialog open={leaving !== null} danger title={`Disconnect ${leaving?.name ?? "this app"}?`} confirmLabel="Disconnect" busy={disconnect.isPending} onCancel={() => setLeaving(null)} onConfirm={() => leaving && disconnect.mutate(leaving.id)}>
        The app is signed out and refused from its next question.
        <Problem error={disconnect.error} className="mt-3" />
      </ConfirmDialog>
    </>
  );
}

/** Questions to paste into the app, each with its own copy button; a screen reader hears "Copied". */
function TryQuestions({ questions }: { questions: string[] }) {
  const [copied, setCopied] = useState<string | null>(null);
  const copy = (q: string) => {
    try {
      void navigator.clipboard?.writeText(q).catch(() => undefined);
    } catch {
      // Clipboard access can be refused; the question stays selectable.
    }
    setCopied(q);
    window.setTimeout(() => setCopied((now) => (now === q ? null : now)), 1500);
  };
  return (
    <>
      <ul className="space-y-2">
        {questions.map((q) => (
          <li key={q} className="flex items-center gap-3 rounded-control bg-surface-2 py-2 pr-2 pl-4">
            <span className="min-w-0 flex-1 text-body text-ink">{q}</span>
            <Button variant="secondary" size="sm" aria-label={`Copy: ${q}`} onClick={() => copy(q)} className="pointer-coarse:min-h-11">
              {copied === q ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
              {copied === q ? "Copied" : "Copy"}
            </Button>
          </li>
        ))}
      </ul>
      <span role="status" aria-live="polite" className="sr-only">
        {copied ? "Copied" : ""}
      </span>
    </>
  );
}

/** The server address with one large copy button, as the screen shows it under the steps. */
function AddressCopy({ url }: { url: string }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    try {
      void navigator.clipboard?.writeText(url);
    } catch {
      // Clipboard access can be refused; the address stays selectable.
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };
  return (
    <div className="flex flex-wrap items-stretch gap-2">
      <code aria-label="Server address" className="min-w-0 flex-1 basis-60 rounded-control border border-line bg-surface-2 px-3 py-2.5 font-mono text-small break-all text-ink">
        {url}
      </code>
      <Button variant="primary" onClick={copy}>
        {copied ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
        {copied ? "Copied" : "Copy address"}
      </Button>
    </div>
  );
}

/** Steps as numbered rows with a round number, as the screen draws them. */
function numbered(items: ReactNode): ReactNode {
  return Children.toArray(items)
    .flatMap((c) => (isValidElement<{ children?: ReactNode }>(c) && c.type === Fragment ? Children.toArray(c.props.children) : [c]))
    .filter(isValidElement)
    .map((li, i) => {
      const { className, children } = li.props as { className?: string; children?: ReactNode };
      // A muted line is a side note to the steps, not a step: it gets no number.
      const note = className?.includes("text-muted");
      return (
        <li key={i} className={cx("flex items-start gap-3", note && "pl-10 text-small")}>
          {!note && (
            <span className="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-surface-2 text-small font-semibold text-ink tnum" aria-hidden>
              {i + 1}
            </span>
          )}
          <div className={cx("min-w-0 flex-1 pt-0.5 [&_code]:mt-1", className)}>{children}</div>
        </li>
      );
    });
}

function Can({ title, items, icon: Icon }: { title: string; items: string[]; icon: LucideIcon }) {
  return (
    <div className="rounded-xl border border-line bg-surface-2 p-4">
      <h3 className="mb-2 flex items-center gap-2 text-body font-semibold text-ink">
        <Icon className="size-4 text-ink-2" aria-hidden />
        {title}
      </h3>
      <ul className="space-y-1.5">
        {items.map((item) => (
          <li key={item} className="flex items-start gap-2 text-small text-ink-2">
            <span className="mt-2 size-1.5 shrink-0 rounded-full bg-ink-2" aria-hidden />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function steps(app: ChatApp, url: string, oauth: boolean): ReactNode {
  const approve = (
    <li>
      A page from Outbound opens: sign in if asked, check the app's name, choose <em>Read only</em> if it should only read, and press <strong>Approve</strong>.
    </li>
  );
  const noSignIn = <li>This server is not on an https address, so apps cannot sign in to it. Use a personal token instead, from API tokens.</li>;
  const install = (href: string, label: string) => (
    <a href={href} className={buttonClass("secondary", "sm")}>
      {label} <ExternalLink className="ml-1 size-3.5" aria-hidden />
    </a>
  );
  switch (app) {
    case "claude":
      return oauth ? (
        <>
          <li>In Claude, open <strong>Customize → Connectors</strong>, click <strong>+ Add</strong>, then <strong>Add custom connector</strong>.</li>
          <li>Name it <strong>Outbound</strong>, paste the address below and click <strong>Continue</strong>.</li>
          <li>Keep the sign-in Claude suggests and click <strong>Add</strong>.</li>
          {approve}
          <li>In a chat, click <strong>+</strong>, then <strong>Connectors</strong>, turn Outbound on and ask a question.</li>
          <li className="text-muted">On a Team or Enterprise plan an Owner adds it first under Organization settings → Connectors; then each person connects it.</li>
        </>
      ) : (
        noSignIn
      );
    case "chatgpt":
      return oauth ? (
        <>
          <li>In ChatGPT on the web, open <strong>chatgpt.com/plugins</strong>, click <strong>+</strong> and choose <strong>Add custom MCP server</strong>.</li>
          <li>Name it <strong>Outbound</strong>, enter the address below as the Server URL and choose <strong>OAuth</strong>.</li>
          <li>Read the warning, continue, then create and install it.</li>
          {approve}
          <li>In a chat, type <strong>@</strong>, pick Outbound and ask a question. In a business workspace an admin may need to allow custom servers.</li>
        </>
      ) : (
        noSignIn
      );
    case "gemini":
      return oauth ? (
        <>
          <li>On a computer, open <strong>gemini.google.com → Settings → Connected Apps</strong>.</li>
          <li>Under Custom apps, click <strong>Add a custom app</strong>, enter the address below and click <strong>Next</strong>.</li>
          {approve}
          <li>In a chat, type <strong>@</strong>, pick Outbound and ask a question.</li>
          <li className="text-muted">Google allows custom apps only for adults in the US with a personal Google Account and Gemini History on.</li>
        </>
      ) : (
        noSignIn
      );
    case "gemini-cli":
      return (
        <>
          <li>Run:<CopyBox text={`gemini mcp add --transport http outbound ${url}`} label="Gemini CLI command" /></li>
          {oauth ? <li>In Gemini CLI, run <code className="font-mono">/mcp auth outbound</code> and sign in in your browser.</li> : noSignIn}
          {oauth && approve}
          <li>Antigravity CLI: add this to <code className="font-mono">~/.gemini/config/mcp_config.json</code>:<CopyBox block text={JSON.stringify({ mcpServers: { outbound: { serverUrl: url } } }, null, 2)} label="Antigravity config" /></li>
        </>
      );
    case "claude-code":
      return (
        <>
          <li>In a terminal, run:<CopyBox text={`claude mcp add --transport http outbound ${url}`} label="Claude Code command" /></li>
          {oauth ? <li>In Claude Code, type <code className="font-mono">/mcp</code>, choose <strong>outbound</strong> and follow the sign-in steps in your browser.</li> : noSignIn}
          {oauth && approve}
        </>
      );
    case "cursor":
      return (
        <>
          <li>{install(cursorLink(url), "Add to Cursor")} and confirm the install, or add the address below in Cursor's MCP settings.</li>
          {oauth ? <li>When Cursor asks Outbound to sign in, continue in your browser.</li> : noSignIn}
          {oauth && approve}
        </>
      );
    case "vscode":
      return (
        <>
          <li>{install(vscodeLink(url), "Add to VS Code")} and install it, or run <strong>MCP: Add Server</strong>, choose HTTP and paste the address.</li>
          {oauth ? <li>Start the server; VS Code asks you to sign in to Outbound.</li> : noSignIn}
          {oauth && approve}
        </>
      );
    default:
      return (
        <>
          <li>Any app that speaks MCP over Streamable HTTP can connect with the address below.</li>
          <li>Apps that take a JSON config can use:<CopyBox block text={JSON.stringify({ mcpServers: { outbound: { url } } }, null, 2)} label="JSON config" /></li>
          <li>Apps that cannot sign in use a personal token in an <code className="font-mono">Authorization: Bearer</code> header (see API tokens).</li>
        </>
      );
  }
}

// ------------------------------------------------------------------ api tokens

const LIFETIMES: [string, string][] = [
  ["90", "90 days"],
  ["30", "30 days"],
  ["365", "A year"],
  ["", "Until I revoke it"],
];

export function TokensTab() {
  const admin = useAdmin();
  const viewing = useViewing();
  const toast = useToast();
  const mcp = useMcp(admin && !viewing);
  const [name, setName] = useState("");
  const [days, setDays] = useState("90");
  const [readOnly, setReadOnly] = useState(false);
  const [made, setMade] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<{ id: string; name: string } | null>(null);
  const create = useMutation({
    mutationFn: () => ok(client.POST("/api/integrations/mcp/tokens", { body: { name: name.trim(), expires_in_days: days ? Number(days) : null, read_only: readOnly } })),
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
      toast({ message: "Token revoked." });
    },
  });
  if (!admin || viewing) return <AdminOnly what="make API tokens" />;
  if (mcp.isError) return <ErrorState onRetry={() => void mcp.refetch()} />;
  if (!mcp.data) return <Block className="h-72" />;
  const data = mcp.data;
  return (
    <>
      <Panel title="Make a token" subtitle="For Claude Code, Cursor and scripts, and for any chat app that cannot sign in.">
        {made && (
          <Notice tone="warn" title="Your token. Copy it now: it is not shown again." className="mb-4">
            <div className="mt-2 space-y-3">
              <CopyBox text={made} label="Token" />
              <Details summary="Ready-made setup">
                <div className="text-small font-semibold text-ink-2">Claude Code</div>
                <CopyBox block label="Claude Code command" text={`claude mcp add --transport http outbound ${data.url} --header "Authorization: Bearer ${made}"`} />
                <div className="text-small font-semibold text-ink-2">Cursor, VS Code and other apps that take JSON</div>
                <CopyBox block label="JSON config" text={JSON.stringify({ mcpServers: { outbound: { url: data.url, headers: { Authorization: `Bearer ${made}` } } } }, null, 2)} />
              </Details>
            </div>
          </Notice>
        )}
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) create.mutate();
          }}
        >
          <div className="flex flex-wrap items-start gap-3">
            <Field label="Name" hint="Which app or computer it is for." className="min-w-56 flex-1">
              {(p) => <Input {...p} value={name} maxLength={100} placeholder="Claude Code on my laptop" onChange={(e) => setName(e.target.value)} />}
            </Field>
            <Field label="Lasts">
              {(p) => (
                <Select {...p} value={days} onChange={(e) => setDays(e.target.value)}>
                  {LIFETIMES.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
          <div className="flex items-start gap-3">
            <Switch checked={readOnly} onChange={setReadOnly} label="Read only" />
            <div>
              <div className="text-body font-semibold text-ink">Read only</div>
              <p className="text-small text-muted">The app can read everything and change nothing: no adding companies, retrying, marking messages sent or editing the profile and campaigns.</p>
            </div>
          </div>
          <Button type="submit" variant="primary" busy={create.isPending} disabled={!name.trim()} disabledReason="Give the token a name first.">
            Make a token
          </Button>
          <Problem error={create.error} />
        </form>
      </Panel>

      <Panel title="Your tokens" subtitle="A token is yours, not the workspace's: it reaches every workspace you are an admin of, and stops working if you stop being one. Changing your password revokes all of them.">
        {data.tokens.length === 0 ? (
          <p className="text-body text-muted">You have no tokens.</p>
        ) : (
          <Rows>
            {data.tokens.map((t) => (
              <li key={t.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <div className="min-w-0 flex-1 basis-48">
                  <div className="text-body font-semibold text-ink">
                    {t.name} <span className="font-mono text-small font-normal text-muted">…{t.last4}</span>
                  </div>
                  <div className="text-small text-muted">
                    {t.read_only ? "Read only" : "Read and change"} · made {ago(t.created_at)} · {t.last_used_at ? `last used ${ago(t.last_used_at)}` : "never used"} · {t.expires_at ? `expires ${new Date(t.expires_at).toLocaleDateString()}` : "does not expire"}
                  </div>
                </div>
                <Button variant="danger" size="sm" onClick={() => setRevoking({ id: t.id, name: t.name })}>
                  Revoke
                </Button>
              </li>
            ))}
          </Rows>
        )}
      </Panel>
      <ConfirmDialog open={revoking !== null} danger title={`Revoke “${revoking?.name ?? ""}”?`} confirmLabel="Revoke" busy={revoke.isPending} onCancel={() => setRevoking(null)} onConfirm={() => revoking && revoke.mutate(revoking.id)}>
        A chat app using this token is refused from its next question.
        <Problem error={revoke.error} className="mt-3" />
      </ConfirmDialog>
    </>
  );
}
