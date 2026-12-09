/**
 * `/help/chat-apps`: a public page anyone can be sent to. What connecting a chat app does, and how,
 * app by app. Steps follow web3's guide (checked against each app's own documentation on
 * 2026-12-01); menu names change, so recheck them when an app is redesigned.
 */
import { Check, Copy, ExternalLink } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, buttonClass } from "../../ui/core";
import { Segmented } from "../../ui/form";
import { LogoMark, usePageTitle } from "./shared";

type App = "claude" | "chatgpt" | "gemini" | "claude-code" | "gemini-cli" | "cursor" | "vscode" | "other";
const APPS: readonly { value: App; label: string }[] = [
  { value: "claude", label: "Claude" },
  { value: "chatgpt", label: "ChatGPT" },
  { value: "gemini", label: "Gemini" },
  { value: "claude-code", label: "Claude Code" },
  { value: "gemini-cli", label: "Gemini CLI" },
  { value: "cursor", label: "Cursor" },
  { value: "vscode", label: "VS Code" },
  { value: "other", label: "Other" },
];

/** The server's own starters (MCP prompts, outbound/api/mcp/prompts.py), by the titles apps show. */
const STARTERS = ["Daily briefing", "What's waiting for me?", "Why did this lead stop?", "My hottest leads", "LinkedIn messages to send", "Weekly report", "Update my pitch"];

const QUESTIONS = ["Give me my Outbound daily briefing", "What's waiting for me?", "Show me my hottest leads", "How many AI credits are left?"];

const cursorLink = (url: string) => `cursor://anysphere.cursor-deeplink/mcp/install?name=outbound&config=${encodeURIComponent(btoa(JSON.stringify({ url })))}`;
const vscodeLink = (url: string) => `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: "outbound", type: "http", url }))}`;

function Copyable({ text, label, block }: { text: string; label: string; block?: boolean }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    void navigator.clipboard?.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <span className="mt-1 flex items-start gap-2">
      {block ? (
        <pre className="min-w-0 flex-1 overflow-x-auto rounded-lg border border-line bg-surface-2 p-2.5 font-mono text-small">{text}</pre>
      ) : (
        <code className="min-w-0 flex-1 rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 font-mono text-small break-all">{text}</code>
      )}
      <Button size="sm" onClick={copy} aria-label={copied ? "Copied" : label}>
        {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
        <span aria-live="polite">{copied ? "Copied" : "Copy"}</span>
      </Button>
    </span>
  );
}

const Install = ({ href, label }: { href: string; label: string }) => (
  <a href={href} className={buttonClass("secondary", "sm")}>
    {label} <ExternalLink className="size-3.5" aria-hidden />
  </a>
);

function steps(app: App, url: string, oauth: boolean): ReactNode {
  const address = <Copyable text={url} label="Copy the server address" />;
  const approve = (
    <li>
      A page from Outbound opens: sign in if asked, check the app's name, choose <em>Read only</em> if it should only read, and press <strong>Approve</strong>.
    </li>
  );
  const token = <li>This server is not on an https address, so apps cannot sign in to it. Use a personal token instead: make one in Outbound under Settings, then Integrations.</li>;
  if (!oauth && app !== "other") return token;
  switch (app) {
    case "claude":
      return (
        <>
          <li>
            In Claude (claude.ai or the desktop app), open <strong>Customize, then Connectors</strong>, click <strong>Add</strong>, then <strong>Add custom connector</strong>.
          </li>
          <li>Name it Outbound, paste this address and click Continue: {address}</li>
          <li>Keep the sign-in Claude suggests and click Add.</li>
          {approve}
          <li>In a chat, open Connectors, turn Outbound on and ask a question. On a Team or Enterprise plan an Owner adds it first, under Organization settings.</li>
        </>
      );
    case "chatgpt":
      return (
        <>
          <li>
            In ChatGPT on the web, open <strong>chatgpt.com/plugins</strong>, click <strong>+</strong> and choose <strong>Add custom MCP server</strong>.
          </li>
          <li>Name it Outbound, enter this address as the Server URL and choose OAuth for authentication: {address}</li>
          <li>Read the warning, continue, create it as a plugin, and install it.</li>
          {approve}
          <li>In a chat, type @, pick Outbound and ask a question. In a business workspace an admin may need to allow custom servers.</li>
        </>
      );
    case "gemini":
      return (
        <>
          <li>
            On a computer, go to <strong>gemini.google.com</strong>, open Settings, then <strong>Connected Apps</strong>.
          </li>
          <li>Under Custom apps, choose Add a custom app, enter this address and click Next: {address}</li>
          <li>Follow the on-screen steps; Outbound registers Gemini by itself.</li>
          {approve}
          <li>In a chat, type @, pick Outbound and ask a question. Google limits custom apps to certain accounts and regions; see its help page.</li>
        </>
      );
    case "claude-code":
      return (
        <>
          <li>
            In a terminal, run: <Copyable text={`claude mcp add --transport http outbound ${url}`} label="Copy the Claude Code command" />
          </li>
          <li>
            In Claude Code, type <code className="font-mono">/mcp</code>, choose <strong>outbound</strong> and follow the sign-in steps in your browser.
          </li>
          {approve}
        </>
      );
    case "gemini-cli":
      return (
        <>
          <li>
            Run: <Copyable text={`gemini mcp add --transport http outbound ${url}`} label="Copy the Gemini CLI command" />
          </li>
          <li>
            In Gemini CLI, run <code className="font-mono">/mcp auth outbound</code> and sign in in your browser (it needs a browser on the same computer).
          </li>
          {approve}
        </>
      );
    case "cursor":
      return (
        <>
          <li>
            <Install href={cursorLink(url)} label="Add to Cursor" /> and confirm the install, or add this address in Cursor's MCP settings: {address}
          </li>
          <li>When Cursor asks Outbound to sign in, continue in your browser.</li>
          {approve}
        </>
      );
    case "vscode":
      return (
        <>
          <li>
            <Install href={vscodeLink(url)} label="Add to VS Code" /> and check the details VS Code shows, or run <strong>MCP: Add Server</strong>, choose HTTP and paste {address}
          </li>
          <li>Start the server; VS Code asks you to sign in to Outbound.</li>
          {approve}
        </>
      );
    default:
      return (
        <>
          <li>Any app that speaks MCP over Streamable HTTP can connect. The address is {address}</li>
          <li>
            Apps that sign in by OAuth find what they need from the address. Apps that take a JSON config can use{" "}
            <Copyable text={JSON.stringify({ mcpServers: { outbound: { url } } }, null, 2)} label="Copy the JSON config" block />
          </li>
          <li>Apps that cannot sign in use a personal token (Settings, then Integrations) in an <code className="font-mono">Authorization: Bearer</code> header.</li>
        </>
      );
  }
}

export function ChatAppsHelp() {
  usePageTitle("Use Outbound from your chat app");
  const [app, setApp] = useState<App>("claude");
  const url = `${window.location.origin}/mcp`;
  const local = ["localhost", "127.0.0.1"].includes(window.location.hostname);
  const oauth = window.location.protocol === "https:" || local;
  return (
    <div className="min-h-screen bg-bg-tint">
      <main className="mx-auto max-w-3xl px-4 py-8 text-body text-ink">
        <a href="/" className="mb-8 inline-flex min-h-11 items-center gap-2.5 rounded-lg" aria-label="Outbound, home">
          <LogoMark size={32} />
          <span className="text-heading font-bold tracking-tight">Outbound</span>
        </a>
        <h1 className="text-page font-semibold">Use Outbound from your chat app</h1>
        <p className="mt-2 text-muted">
          Connect Claude, ChatGPT, Gemini, Claude Code, Gemini CLI, Cursor or VS Code to Outbound once, then ask about your leads, drafts, runs and credits without opening Outbound. Workspace admins can connect; a member can ask an admin.
        </p>

        <h2 className="mt-8 text-title font-semibold">What it can do</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>Read what you see in Outbound, in the workspaces you are an admin of.</li>
          <li>Make a change only when you ask: add companies, retry a failed lead, mark a LinkedIn message sent, edit your profile and campaigns (an edit can be previewed first).</li>
          <li>Never approve or send an email, change other settings, or see a password or secret. Those stay in Outbound.</li>
        </ul>

        <h2 className="mt-8 text-title font-semibold">Connect it</h2>
        <div className="mt-3 space-y-3">
          <div className="overflow-x-auto"><Segmented label="Your chat app" value={app} options={APPS} onChange={setApp} /></div>
          <ol className="list-decimal space-y-2 pl-5">{steps(app, url, oauth)}</ol>
        </div>

        <h2 className="mt-8 text-title font-semibold">Things to ask</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {QUESTIONS.map((q) => (
            <li key={q}>"{q}"</li>
          ))}
        </ul>
        <p className="mt-3 text-muted">
          You need not type these. Most apps list Outbound's ready-made starters in their prompt or slash menu:{" "}
          {STARTERS.map((s, i) => (
            <span key={s}>
              <strong className="font-semibold text-ink">{s}</strong>
              {i < STARTERS.length - 2 ? ", " : i === STARTERS.length - 2 ? " and " : "."}
            </span>
          ))}
        </p>

        <h2 className="mt-8 text-title font-semibold">Stay in control</h2>
        <p className="mt-2">
          See and disconnect connected apps in Outbound under <strong>Settings, then Integrations</strong>. Approve an app as <em>Read only</em> if it should never change anything. Changing your password disconnects every app.
        </p>
        <p className="mt-8">
          <a href="/" className={buttonClass("primary")}>
            Open Outbound
          </a>
        </p>
      </main>
    </div>
  );
}
