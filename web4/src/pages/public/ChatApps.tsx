/**
 * `/help/chat-apps`: the public feature page for using Outbound from a chat app (the MCP server,
 * outbound/api/mcp/). Anyone can be sent to it. Sections: hero with the apps it works with, the
 * server address to copy (always this page's own origin + /mcp), three steps per app in tabs,
 * things to ask, what it can and cannot do, four safety points, questions, and a closing call to
 * action: "Request an invite" when signed out, "Connect a chat app" (Settings → Chat apps) for a
 * signed-in admin.
 *
 * Every claim is checked against the server: admins only and read-only tokens refused on changes
 * (access.py), `check_only` previews and AI credits spent only by actions that start research
 * (tools_write.py; reads never pass through the meter), the starters (prompts.py). App steps were
 * checked against each app's own documentation on 2026-12-01; menu names change, so recheck them
 * when an app is redesigned.
 */
import { Ban, Check, ChevronDown, Copy, ExternalLink, Eye, MessageSquare, ShieldCheck, Unplug, UserCog } from "lucide-react";
import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { homeFor, inWorkspace, useMe } from "../../app/session";
import { cx } from "../../lib/cx";
import { Button, buttonClass } from "../../ui/core";
import { ASK_FOR_INVITATION, Wordmark, usePageTitle } from "./shared";

type App = "claude" | "chatgpt" | "gemini" | "claude-code" | "gemini-cli" | "cursor" | "vscode" | "other";
const APPS: readonly { value: App; label: string }[] = [
  { value: "claude", label: "Claude" },
  { value: "chatgpt", label: "ChatGPT" },
  { value: "gemini", label: "Gemini" },
  { value: "claude-code", label: "Claude Code" },
  { value: "gemini-cli", label: "Gemini CLI" },
  { value: "cursor", label: "Cursor" },
  { value: "vscode", label: "VS Code" },
  { value: "other", label: "Other apps" },
];
const WORKS_WITH = ["Claude", "ChatGPT", "Gemini", "Claude Code", "Gemini CLI", "Cursor", "VS Code", "Any MCP app"];

/** The server's own starters (MCP prompts, outbound/api/mcp/prompts.py), by the titles apps show. */
const STARTERS = ["Daily briefing", "What's waiting for me?", "Why did this lead stop?", "My hottest leads", "LinkedIn messages to send", "Weekly report", "Update my pitch"];

const QUESTIONS = [
  "What needs me today?",
  "Go through my hot leads and tell me what to do next for each.",
  "Which LinkedIn messages should I send today?",
  "Why did Northwind Freight stop, and what can I do about it?",
  "How many AI credits are left, and where did they go?",
  "Add Acme Robotics and Fabrikam Labs to Outbound.",
];

/** outbound/api/mcp/tools_write.py: the seven tools that change something. */
const CAN = [
  "Read your leads, drafts, LinkedIn messages, runs, reports and AI credits",
  "Add up to 20 companies at a time, after you say yes",
  "Retry a failed lead",
  "Mark a LinkedIn message as sent",
  "Edit your sender profile and campaigns, or create a campaign, showing the changes first",
  "Save your own plan for a lead",
];
/** outbound_web_app_only's actions: done only in the web app. */
const CANNOT = ["Approve, edit, reject or send an email", "Switch or pause a campaign", "Start a run or stop the engine", "Change settings, mailboxes or the team", "Delete a lead", "See a password, token or secret"];

const SAFETY = [
  { icon: UserCog, title: "Admins only", text: "Only workspace admins can connect, and an app opens only the workspaces you are an admin of." },
  { icon: Eye, title: "Read only, if you want", text: "Choose Read only when you approve the app. It can then never change anything." },
  { icon: ShieldCheck, title: "Nothing sent from the chat", text: "A chat app cannot approve or send an email. Approving and sending happen only in Outbound." },
  { icon: Unplug, title: "Disconnect any time", text: "See and remove apps in Settings, then Chat apps. Changing your password disconnects every app." },
];

const FAQ: { q: string; a: ReactNode }[] = [
  {
    q: "Does asking cost AI credits?",
    a: "Reading and asking use no AI credits; actions that start research do, such as adding companies. Your chat app says what it will do and asks you first. Your chat app's own plan is separate from Outbound.",
  },
  { q: "Can a team member connect?", a: "Not yet. Only workspace admins can connect a chat app. A member can ask an admin of the workspace to connect, or to make them an admin." },
  {
    q: "Does Gemini work for everyone?",
    a: "No. Google limits custom apps in Gemini to certain accounts and regions; see Google's help page. If your account cannot add one, use another app from the list, such as Claude, ChatGPT or Gemini CLI.",
  },
  {
    q: "What does Read only change?",
    a: "An app approved as Read only can read what you see in Outbound, but cannot add companies, retry leads, mark messages sent or edit anything. Settings, then Chat apps, shows which apps are read only.",
  },
  {
    q: "What happens to my data in the chat app?",
    a: "What Outbound answers becomes part of your chat, so the chat app's own terms and history settings apply to it. Outbound never gives a chat app a password, token or secret.",
  },
];

const cursorLink = (url: string) => `cursor://anysphere.cursor-deeplink/mcp/install?name=outbound&config=${encodeURIComponent(btoa(JSON.stringify({ url })))}`;
const vscodeLink = (url: string) => `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: "outbound", type: "http", url }))}`;

/** Text with a copy button. The button keeps one name; a live region says when it is copied. */
function Copyable({ text, label, block, large }: { text: string; label: string; block?: boolean; large?: boolean }) {
  const [said, setSaid] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setSaid("Copied");
    } catch {
      setSaid("Could not copy. Select the text and copy it.");
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setSaid(""), 2000);
  };
  const copied = said === "Copied";
  return (
    <span className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-start">
      {block ? (
        <pre className="min-w-0 flex-1 overflow-x-auto rounded-lg border border-line bg-surface-2 p-2.5 font-mono text-small">{text}</pre>
      ) : (
        <code className={cx("min-w-0 flex-1 rounded-lg border border-line bg-surface-2 font-mono break-all text-ink", large ? "px-3 py-2.5 text-body" : "px-2.5 py-1.5 text-small")}>{text}</code>
      )}
      <Button size={large ? "md" : "sm"} onClick={() => void copy()} aria-label={label} className="min-h-11 self-start">
        {copied ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
        {copied ? "Copied" : "Copy"}
      </Button>
      <span className="sr-only" role="status" aria-live="polite">
        {said}
      </span>
    </span>
  );
}

const Install = ({ href, label }: { href: string; label: string }) => (
  <a href={href} className={buttonClass("secondary", "sm", "min-h-11")}>
    {label} <ExternalLink className="size-3.5" aria-hidden />
  </a>
);

const Code = ({ children }: { children: ReactNode }) => <code className="font-mono text-small">{children}</code>;

/** What differs per app: how to add Outbound, how it starts the sign-in, how to ask, and a note. */
type Guide = { add: ReactNode; signIn?: ReactNode; ask: ReactNode; note?: ReactNode };

function guide(app: App, url: string): Guide {
  const inChat = "In a chat, type @, pick Outbound and ask a question.";
  switch (app) {
    case "claude":
      return {
        add: (
          <>
            In Claude (claude.ai or the desktop app), open <strong>Customize, then Connectors</strong>. Click <strong>Add</strong>, then <strong>Add custom connector</strong>. Name it Outbound, paste the address, click Continue, keep the sign-in Claude
            suggests and click Add.
          </>
        ),
        ask: "In a chat, open Connectors, turn Outbound on and ask: What needs me today?",
        note: "On a Team or Enterprise plan, an Owner adds the connector first, under Organization settings.",
      };
    case "chatgpt":
      return {
        add: (
          <>
            In ChatGPT on the web, open <strong>chatgpt.com/plugins</strong>, click <strong>+</strong> and choose <strong>Add custom MCP server</strong>. Name it Outbound, enter the address as the Server URL and choose OAuth. Read the warning, continue,
            create it as a plugin and install it.
          </>
        ),
        ask: inChat,
        note: "In a business workspace, an admin may need to allow custom servers first.",
      };
    case "gemini":
      return {
        add: (
          <>
            On a computer, go to <strong>gemini.google.com</strong>, open Settings, then <strong>Connected Apps</strong>. Under Custom apps, choose Add a custom app, enter the address and click Next. Follow the steps; Outbound registers Gemini by
            itself.
          </>
        ),
        ask: inChat,
        note: "Google limits custom apps to certain accounts and regions; see its help page.",
      };
    case "claude-code":
      return {
        add: (
          <>
            In a terminal, run: <Copyable text={`claude mcp add --transport http outbound ${url}`} label="Copy the Claude Code command" />
          </>
        ),
        signIn: (
          <>
            In Claude Code, type <Code>/mcp</Code>, choose <strong>outbound</strong> and follow the sign-in steps in your browser.{" "}
          </>
        ),
        ask: "Ask Claude Code a question about your workspace, such as: What needs me today?",
      };
    case "gemini-cli":
      return {
        add: (
          <>
            In a terminal, run: <Copyable text={`gemini mcp add --transport http outbound ${url}`} label="Copy the Gemini CLI command" />
          </>
        ),
        signIn: (
          <>
            In Gemini CLI, run <Code>/mcp auth outbound</Code> and sign in in your browser (it needs a browser on the same computer).{" "}
          </>
        ),
        ask: "Ask Gemini CLI a question about your workspace, such as: What needs me today?",
      };
    case "cursor":
      return {
        add: (
          <>
            <Install href={cursorLink(url)} label="Add to Cursor" />
            <span className="mt-2 block">Confirm the install, or add the address in Cursor's MCP settings.</span>
          </>
        ),
        signIn: "When Cursor asks Outbound to sign in, continue in your browser. ",
        ask: "Ask Cursor's agent a question about your workspace, such as: What needs me today?",
      };
    case "vscode":
      return {
        add: (
          <>
            <Install href={vscodeLink(url)} label="Add to VS Code" />
            <span className="mt-2 block">
              Check the details VS Code shows, or run <strong>MCP: Add Server</strong>, choose HTTP and paste the address.
            </span>
          </>
        ),
        signIn: "Start the server; VS Code asks you to sign in to Outbound. ",
        ask: "Ask in VS Code's chat, in agent mode, a question about your workspace.",
      };
    default:
      return {
        add: (
          <>
            Any app that speaks MCP over Streamable HTTP can connect with the address. Apps that take a JSON config can use:
            <Copyable text={JSON.stringify({ mcpServers: { outbound: { url } } }, null, 2)} label="Copy the JSON config" block />
          </>
        ),
        signIn: "Apps that sign in by OAuth find what they need from the address. ",
        ask: "Ask the app a question about your workspace, such as: What needs me today?",
        note: (
          <>
            Apps that cannot sign in use a personal token (in Outbound, Settings, then API tokens) in an <Code>Authorization: Bearer</Code> header.
          </>
        ),
      };
  }
}

const APPROVE = (
  <>
    A page from Outbound opens. Sign in if asked, check the app's name, choose <em>Read only</em> if it should only read, and press <strong>Approve</strong>.
  </>
);

/** App tabs: arrow keys, Home and End move between them (roving tabindex), as the ARIA tabs pattern says. */
function AppTabs({ value, onChange, panelId }: { value: App; onChange: (app: App) => void; panelId: string }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: KeyboardEvent, i: number) => {
    const last = APPS.length - 1;
    const next = e.key === "ArrowRight" ? (i === last ? 0 : i + 1) : e.key === "ArrowLeft" ? (i === 0 ? last : i - 1) : e.key === "Home" ? 0 : e.key === "End" ? last : null;
    if (next === null) return;
    e.preventDefault();
    onChange(APPS[next]!.value);
    refs.current[next]?.focus();
  };
  return (
    <div role="tablist" aria-label="Your chat app" className="flex flex-wrap gap-x-1 border-b border-line">
      {APPS.map((a, i) => {
        const selected = a.value === value;
        return (
          <button
            key={a.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`tab-${a.value}`}
            aria-selected={selected}
            aria-controls={panelId}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(a.value)}
            onKeyDown={(e) => onKey(e, i)}
            className={cx(
              "-mb-px min-h-11 border-b-2 px-3 text-small font-semibold transition-colors duration-150",
              selected ? "border-primary text-ink" : "border-transparent text-ink-2 hover:border-line-strong hover:text-ink",
            )}
          >
            {a.label}
          </button>
        );
      })}
    </div>
  );
}

const Eyebrow = ({ children }: { children: ReactNode }) => <div className="text-label font-semibold tracking-wide text-primary-on-soft uppercase">{children}</div>;

export function ChatAppsHelp() {
  usePageTitle("Use Outbound from Claude, ChatGPT or Gemini");
  const [app, setApp] = useState<App>("claude");
  const panelId = useId();
  const me = useMe();
  const url = `${window.location.origin}/mcp`;
  const local = ["localhost", "127.0.0.1"].includes(window.location.hostname);
  const oauth = window.location.protocol === "https:" || local;
  const g = guide(app, url);
  const steps = [
    { title: "Add Outbound", text: g.add },
    {
      title: "Approve it in Outbound",
      text: (
        <>
          {g.signIn}
          {APPROVE}
        </>
      ),
    },
    { title: "Ask a question", text: g.ask },
  ];

  const slug = me.data ? homeFor(me.data) : null;
  const admin = Boolean(slug && me.data?.workspaces.find((w) => w.slug === slug)?.role === "admin");
  const signedIn = Boolean(me.data);

  return (
    <div className="min-h-screen bg-bg text-ink">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-10 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2">
        Skip to the page
      </a>
      <header className="border-b border-line bg-bg">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3 lg:px-6">
          <a href="/" className="inline-flex min-h-11 items-center rounded-lg" aria-label="Outbound, home">
            <Wordmark size={28} />
          </a>
          {!me.isPending && (
            <a href={signedIn ? "/" : "/sign-in"} className="inline-flex min-h-11 items-center rounded-lg px-2 text-small font-semibold text-ink-2 hover:text-ink hover:underline">
              {signedIn ? "Open Outbound" : "Sign in"}
            </a>
          )}
        </div>
      </header>

      <main id="main">
        <section className="border-b border-line bg-bg-tint">
          <div className="mx-auto max-w-5xl px-4 py-12 lg:px-6 lg:py-16">
            <Eyebrow>Chat apps</Eyebrow>
            <h1 className="mt-2 max-w-3xl text-page font-semibold text-ink md:text-display">Use Outbound from Claude, ChatGPT or Gemini</h1>
            <p className="mt-4 text-lead text-ink-2">
              Connect your workspace once. Then ask what needs you, go through your hot leads or add companies from the chat you already use. Approving and sending stay in Outbound.
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-2">
              <span className="mr-1 text-small text-muted">Works with</span>
              <ul className="flex flex-wrap gap-2" aria-label="Works with">
                {WORKS_WITH.map((w) => (
                  <li key={w} className="inline-flex min-h-7 items-center rounded-full border border-line-strong bg-surface px-3 text-small font-semibold text-ink">
                    {w}
                  </li>
                ))}
              </ul>
            </div>
            <p className="mt-4 text-small text-muted">One address · Sign-in with OAuth 2.1 · Nothing is sent from the chat</p>
          </div>
        </section>

        <div className="mx-auto max-w-5xl space-y-14 px-4 py-12 lg:px-6">
          <section aria-labelledby="address-title" className="card p-5 sm:p-6">
            <h2 id="address-title" className="text-small font-semibold text-ink">
              Server address
            </h2>
            <Copyable text={url} label="Copy the server address" large />
            <p className="mt-2 text-small text-muted">
              {oauth ? "Paste this into your chat app. It signs you in to Outbound; there is no key to manage." : "This server is not on an https address, so apps cannot sign in to it. Use a personal token instead: in Outbound, Settings, then API tokens."}
            </p>
          </section>

          <section aria-labelledby="steps-title">
            <h2 id="steps-title" className="text-title font-semibold text-ink">
              Connect in three steps
            </h2>
            <div className="mt-4">
              <AppTabs value={app} onChange={setApp} panelId={panelId} />
              <div id={panelId} role="tabpanel" aria-labelledby={`tab-${app}`} tabIndex={0} className="pt-5">
                {!oauth && app !== "other" ? (
                  <p className="card p-5 text-body text-ink">This server is not on an https address, so {APPS.find((a) => a.value === app)?.label} cannot sign in to it. Use a personal token instead, from an app that takes one: see Other apps.</p>
                ) : (
                  <>
                    <ol className="grid gap-4 md:grid-cols-3">
                      {steps.map((s, i) => (
                        <li key={s.title} className="card p-5">
                          <span className="tnum grid size-7 place-items-center rounded-full bg-primary-soft text-small font-semibold text-primary-on-soft" aria-hidden>
                            {i + 1}
                          </span>
                          <h3 className="mt-3 text-heading font-semibold text-ink">
                            <span className="sr-only">Step {i + 1}: </span>
                            {s.title}
                          </h3>
                          <div className="mt-1 text-body text-ink-2">{s.text}</div>
                        </li>
                      ))}
                    </ol>
                    {g.note && <p className="mt-3 text-small text-muted">{g.note}</p>}
                  </>
                )}
              </div>
            </div>
          </section>

          <section aria-labelledby="ask-title">
            <h2 id="ask-title" className="text-title font-semibold text-ink">
              Things to ask
            </h2>
            <ul className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {QUESTIONS.map((q) => (
                <li key={q} className="flex items-start gap-3 rounded-xl border border-line bg-surface px-4 py-3 text-body text-ink">
                  <MessageSquare className="mt-1 size-4 shrink-0 text-primary" aria-hidden />
                  <span>“{q}”</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-small text-muted">
              You need not type these. Most apps also list Outbound's starters in their prompt or slash menu:{" "}
              {STARTERS.map((s, i) => (
                <span key={s}>
                  <strong className="font-semibold text-ink-2">{s}</strong>
                  {i < STARTERS.length - 2 ? ", " : i === STARTERS.length - 2 ? " and " : "."}
                </span>
              ))}
            </p>
          </section>

          <section aria-labelledby="can-title">
            <h2 id="can-title" className="sr-only">
              What it can and cannot do
            </h2>
            <div className="grid gap-4 md:grid-cols-2">
              <div className="card p-5">
                <h3 className="text-heading font-semibold text-ink">It can</h3>
                <ul className="mt-3 space-y-2.5">
                  {CAN.map((c) => (
                    <li key={c} className="flex items-start gap-2.5 text-body text-ink">
                      <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-good-soft" aria-hidden>
                        <Check className="size-3.5 text-good" />
                      </span>
                      {c}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="card p-5">
                <h3 className="text-heading font-semibold text-ink">It cannot</h3>
                <ul className="mt-3 space-y-2.5">
                  {CANNOT.map((c) => (
                    <li key={c} className="flex items-start gap-2.5 text-body text-ink">
                      <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-surface-2" aria-hidden>
                        <Ban className="size-3.5 text-muted" />
                      </span>
                      {c}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            <p className="mt-3 text-small text-muted">For what it cannot do, it gives you a link to the right page in Outbound.</p>
          </section>

          <section aria-labelledby="control-title">
            <h2 id="control-title" className="text-title font-semibold text-ink">
              You stay in control
            </h2>
            <ul className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {SAFETY.map(({ icon: Icon, title, text }) => (
                <li key={title} className="card p-5">
                  <span className="grid size-9 place-items-center rounded-xl bg-primary-soft" aria-hidden>
                    <Icon className="size-4.5 text-primary-on-soft" />
                  </span>
                  <h3 className="mt-3 text-heading font-semibold text-ink">{title}</h3>
                  <p className="mt-1 text-small text-muted">{text}</p>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="faq-title">
            <h2 id="faq-title" className="text-title font-semibold text-ink">
              Questions
            </h2>
            <div className="mt-4 divide-y divide-line rounded-card border border-line bg-surface">
              {FAQ.map((f, i) => (
                <details key={f.q} className="group" open={i === 0}>
                  <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 px-5 py-3 text-body font-semibold text-ink hover:bg-surface-2 [&::-webkit-details-marker]:hidden">
                    <span>{f.q}</span>
                    <ChevronDown className="size-4 shrink-0 text-muted transition-transform duration-150 group-open:rotate-180 motion-reduce:transition-none" aria-hidden />
                  </summary>
                  <p className="px-5 pb-4 text-body text-ink-2">{f.a}</p>
                </details>
              ))}
            </div>
          </section>
        </div>

        <section aria-labelledby="cta-title" className="border-t border-line bg-bg-tint">
          <div className="mx-auto flex max-w-5xl flex-col gap-4 px-4 py-12 sm:flex-row sm:items-center sm:justify-between lg:px-6">
            <div>
              <h2 id="cta-title" className="text-title font-semibold text-ink">
                Ask your first question
              </h2>
              {signedIn && !admin && <p className="mt-1 text-small text-muted">Only workspace admins can connect a chat app. Ask an admin of your workspace.</p>}
              {!signedIn && !me.isPending && <p className="mt-1 text-small text-muted">Accounts are by invitation during the alpha.</p>}
            </div>
            {!me.isPending && (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                {!signedIn && (
                  <>
                    <a href={ASK_FOR_INVITATION} className={buttonClass("primary")}>
                      Request an invite
                    </a>
                    <a href="/sign-in" className={buttonClass("tertiary")}>
                      Sign in
                    </a>
                  </>
                )}
                {signedIn && admin && slug && (
                  <>
                    <a href={inWorkspace(slug, "/settings?tab=chat")} className={buttonClass("primary")}>
                      Connect a chat app
                    </a>
                    <a href="/" className={buttonClass("tertiary")}>
                      Open Outbound
                    </a>
                  </>
                )}
                {signedIn && !admin && (
                  <a href="/" className={buttonClass("secondary")}>
                    Open Outbound
                  </a>
                )}
              </div>
            )}
          </div>
        </section>
      </main>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-4 lg:px-6">
          <span className="text-small text-muted">Outbound</span>
          <a href="/remove-my-data" className="inline-flex min-h-11 items-center rounded-lg px-2 text-small font-semibold text-ink-2 hover:text-ink hover:underline">
            Remove my data
          </a>
        </div>
      </footer>
    </div>
  );
}
