/**
 * How to connect each chat app to Outbound's MCP server, step by step, with one-click install
 * links where the app has them. Used on Settings → Integrations and on the public help page
 * (/help/chat-apps). Checked against each app's own documentation on 2026-12-01: Claude
 * (support.claude.com, custom connectors), ChatGPT (developers.openai.com, "Add custom MCP
 * server"), Gemini (Gemini Apps Help, "Connect & manage custom apps"; Gemini Enterprise,
 * "Set up your custom MCP server connection"), Gemini CLI (geminicli.com, MCP servers) and
 * Antigravity CLI (antigravity.google/docs/mcp), Claude Code (code.claude.com/docs/en/mcp),
 * Cursor (install links, now documented at docs.grok.com) and VS Code (code.visualstudio.com). Menu names change; recheck
 * them when an app is redesigned.
 */
import { Copy, ExternalLink } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, Segmented, buttonClass } from "./compat";

export type ChatApp = "claude" | "chatgpt" | "gemini" | "claude-code" | "gemini-cli" | "cursor" | "vscode" | "other";

const APPS: readonly (readonly [ChatApp, string])[] = [
  ["claude", "Claude"],
  ["chatgpt", "ChatGPT"],
  ["gemini", "Gemini"],
  ["claude-code", "Claude Code"],
  ["gemini-cli", "Gemini CLI"],
  ["cursor", "Cursor"],
  ["vscode", "VS Code"],
  ["other", "Other"],
];

/** Cursor's install link: the server's config, base64, in a cursor:// deep link. */
export const cursorLink = (url: string) => `cursor://anysphere.cursor-deeplink/mcp/install?name=outbound&config=${encodeURIComponent(btoa(JSON.stringify({ url })))}`;
/** VS Code's install link: the server as JSON in a vscode:mcp/install link. */
export const vscodeLink = (url: string) => `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: "outbound", type: "http", url }))}`;
export const claudeCodeCommand = (url: string) => `claude mcp add --transport http outbound ${url}`;
export const geminiCliCommand = (url: string) => `gemini mcp add --transport http outbound ${url}`;
/** Antigravity CLI reads remote servers from ~/.gemini/config/mcp_config.json, by serverUrl. */
export const antigravityConfig = (url: string) => JSON.stringify({ mcpServers: { outbound: { serverUrl: url } } }, null, 2);

/** Questions worth asking first; the server also offers them as starters (MCP prompts). */
export const FIRST_QUESTIONS = ["Give me my Outbound daily briefing", "What's waiting for me?", "Show me my hottest leads", "Why did Northwind stop?", "How many AI credits are left?"];

/** The same, for a job seeker's workspace. */
export const SEEKER_QUESTIONS = ["Give me my Outbound daily briefing", "What's waiting for me?", "Show me my best matches", "Why did Northwind stop?", "How many AI credits are left?"];

export function ConnectGuide({ url, oauth, app, onApp, tokenHint }: { url: string; oauth: boolean; app: ChatApp; onApp: (app: ChatApp) => void; tokenHint?: ReactNode }) {
  return (
    <div className="space-y-3" data-testid="connect-guide">
      <Segmented label="Your chat app" value={app} options={APPS} onChange={onApp} />
      <ol className="list-decimal space-y-2 pl-5 text-body">{steps(app, url, oauth, tokenHint)}</ol>
    </div>
  );
}

function steps(app: ChatApp, url: string, oauth: boolean, tokenHint?: ReactNode): ReactNode {
  const address = <Copyable text={url} label="Copy the server address" />;
  const signIn = <li>A page from Outbound opens: sign in if asked, check the app's name, tick <em>Read only</em> if it should only read, and press <strong>Approve</strong>.</li>;
  const noSignIn = (
    <li>
      This server is not on an https address, so apps cannot sign in to it. Use a personal token instead{tokenHint ? <>: {tokenHint}</> : "."}
    </li>
  );
  switch (app) {
    case "claude":
      return oauth ? (
        <>
          <li>In Claude (claude.ai or the desktop app), open <strong>Customize → Connectors</strong>, click <strong>+ Add</strong>, then <strong>Add custom connector</strong>.</li>
          <li>Name it <strong>Outbound</strong>, paste this address and click <strong>Continue</strong>: {address}</li>
          <li>Keep the sign-in Claude suggests (<em>Sign in now</em>, with <em>Use Claude's published identity</em>) and click <strong>Add</strong>.</li>
          {signIn}
          <li>In a chat, click <strong>+</strong>, then <strong>Connectors</strong>, turn Outbound on and ask a question.</li>
          <li className="text-muted">On a Team or Enterprise plan an Owner adds it first, under <em>Organization settings → Connectors → Add → Custom → Web</em>; then each person clicks <strong>Connect</strong> under <em>Customize → Connectors</em>. Free plans allow one custom connector.</li>
        </>
      ) : noSignIn;
    case "chatgpt":
      return oauth ? (
        <>
          <li>In ChatGPT on the web, open <strong>chatgpt.com/plugins</strong>, click <strong>+</strong> and choose <strong>Add custom MCP server</strong>.</li>
          <li>Name it <strong>Outbound</strong>, enter this address as the <strong>Server URL</strong> and choose <strong>OAuth</strong> for authentication: {address}</li>
          <li>Read the warning, click <strong>I understand and want to continue</strong>, then <strong>Create as a plugin</strong>, and install it.</li>
          {signIn}
          <li>In a chat, type <strong>@</strong>, pick Outbound and ask a question. In a business workspace an admin may need to allow custom servers.</li>
        </>
      ) : noSignIn;
    case "gemini":
      return oauth ? (
        <>
          <li>On a computer, go to <strong>gemini.google.com</strong>, click <strong>Settings</strong> at the bottom, then <strong>Connected Apps</strong> (if it is not there: <strong>Personal Intelligence → Connected Apps</strong>).</li>
          <li>Under <em>Custom apps</em>, click <strong>Add a custom app</strong>, enter this address and click <strong>Next</strong>: {address}</li>
          <li>Follow the on-screen steps; Outbound registers Gemini by itself, so leave <em>Advanced features</em> alone.</li>
          {signIn}
          <li>In a chat, type <strong>@</strong>, pick Outbound and ask a question. It then also works in the Gemini mobile app.</li>
          <li className="text-muted">Google allows custom apps only for people 18 or over in the US, signed in with a personal Google Account (not work or school), with Gemini History on, in English. Gemini Enterprise needs an OAuth client its admin creates by hand, which Outbound does not offer yet.</li>
        </>
      ) : noSignIn;
    case "gemini-cli":
      return (
        <>
          <li>
            <strong>Gemini CLI:</strong> run <Copyable text={geminiCliCommand(url)} label="Copy the Gemini CLI command" />
          </li>
          {oauth ? (
            <li>
              In Gemini CLI, run <code className="font-mono">/mcp auth outbound</code> and sign in in your browser (it needs a browser on the same computer). Outbound's page asks you to approve it.
            </li>
          ) : (
            noSignIn
          )}
          <li>
            <strong>Antigravity CLI</strong> (which replaced Gemini CLI for unpaid and Google One users): add this to <code className="font-mono">~/.gemini/config/mcp_config.json</code>
            <Copyable text={antigravityConfig(url)} label="Copy the Antigravity CLI config" block />
            {oauth ? "It signs in to Outbound by itself; type /mcp to see the server and approve it on Outbound's page." : null}
          </li>
        </>
      );
    case "claude-code":
      return (
        <>
          <li>In a terminal, run: <Copyable text={claudeCodeCommand(url)} label="Copy the Claude Code command" /></li>
          {oauth ? (
            <>
              <li>In Claude Code, type <code className="font-mono">/mcp</code>, choose <strong>outbound</strong> and follow the sign-in steps in your browser.</li>
              {signIn}
            </>
          ) : (
            noSignIn
          )}
        </>
      );
    case "cursor":
      return (
        <>
          <li>
            <InstallLink href={cursorLink(url)} label="Add to Cursor" /> and confirm the install (or add this address in Cursor's MCP settings: {address})
          </li>
          {oauth ? (
            <>
              <li>When Cursor asks Outbound to sign in, continue in your browser.</li>
              {signIn}
            </>
          ) : (
            noSignIn
          )}
        </>
      );
    case "vscode":
      return (
        <>
          <li>
            <InstallLink href={vscodeLink(url)} label="Add to VS Code" />, check the details VS Code shows and install (or run <strong>MCP: Add Server</strong>, choose <strong>HTTP (HTTP or Server-Sent Events)</strong> and paste {address})
          </li>
          {oauth ? (
            <>
              <li>Start the server; VS Code asks you to sign in to Outbound.</li>
              {signIn}
            </>
          ) : (
            noSignIn
          )}
        </>
      );
    default:
      return (
        <>
          <li>Any app that speaks MCP over Streamable HTTP can connect. The address is {address}</li>
          <li>
            {oauth ? "Apps that sign in by OAuth find everything they need from the address. " : ""}
            Apps that take a JSON config can use{" "}
            <Copyable text={JSON.stringify({ mcpServers: { outbound: { url } } }, null, 2)} label="Copy the JSON config" block />
          </li>
          <li>Apps that cannot sign in use a personal token in an <code className="font-mono">Authorization: Bearer</code> header{tokenHint ? <>: {tokenHint}</> : "."}</li>
        </>
      );
  }
}

function InstallLink({ href, label }: { href: string; label: string }) {
  return (
    <a href={href} className={buttonClass("primary", "sm")}>
      {label} <ExternalLink className="size-3.5" aria-hidden />
    </a>
  );
}

function Copyable({ text, label, block }: { text: string; label: string; block?: boolean }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    void navigator.clipboard?.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <span className={block ? "mt-1 flex items-start gap-2" : "mt-1 flex items-center gap-2"}>
      {block ? (
        <pre className="min-w-0 flex-1 overflow-x-auto rounded-lg border border-line bg-surface-2 p-2.5 font-mono text-small">{text}</pre>
      ) : (
        <code className="min-w-0 flex-1 break-all rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 font-mono text-small">{text}</code>
      )}
      <Button variant="secondary" size="sm" onClick={copy} aria-label={label}>
        {copied ? "Copied" : <Copy className="size-3.5" aria-hidden />}
      </Button>
    </span>
  );
}
