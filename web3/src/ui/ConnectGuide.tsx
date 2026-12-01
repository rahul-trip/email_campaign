/**
 * How to connect each chat app to Outbound's MCP server, step by step, with one-click install
 * links where the app has them. Used on Settings → Integrations and on the public help page
 * (/help/chat-apps). Menu names in other apps change; the steps say where to look, not every
 * pixel.
 */
import { Copy, ExternalLink } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, Segmented, buttonClass } from "./compat";

export type ChatApp = "claude" | "chatgpt" | "claude-code" | "cursor" | "vscode" | "other";

const APPS: readonly (readonly [ChatApp, string])[] = [
  ["claude", "Claude"],
  ["chatgpt", "ChatGPT"],
  ["claude-code", "Claude Code"],
  ["cursor", "Cursor"],
  ["vscode", "VS Code"],
  ["other", "Other"],
];

/** Cursor's install link: the server's config, base64, in a cursor:// deep link. */
export const cursorLink = (url: string) => `cursor://anysphere.cursor-deeplink/mcp/install?name=outbound&config=${encodeURIComponent(btoa(JSON.stringify({ url })))}`;
/** VS Code's install link: the server as JSON in a vscode:mcp/install link. */
export const vscodeLink = (url: string) => `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: "outbound", type: "http", url }))}`;
export const claudeCodeCommand = (url: string) => `claude mcp add --transport http outbound ${url}`;

/** Questions worth asking first; the server also offers them as starters (MCP prompts). */
export const FIRST_QUESTIONS = ["Give me my Outbound daily briefing", "What's waiting for me?", "Show me my hottest leads", "Why did Northwind stop?", "How many AI credits are left?"];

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
          <li>In Claude (claude.ai or the desktop app), open <strong>Settings → Connectors</strong> and choose <strong>Add custom connector</strong>. On a Team or Enterprise plan an owner may need to add it first.</li>
          <li>Name it <strong>Outbound</strong> and paste this address: {address}</li>
          <li>Press <strong>Add</strong>, then <strong>Connect</strong>.</li>
          {signIn}
          <li>In a chat, turn Outbound on in the tools menu and ask a question.</li>
        </>
      ) : noSignIn;
    case "chatgpt":
      return oauth ? (
        <>
          <li>In ChatGPT, open <strong>Settings → Apps &amp; Connectors</strong>. If there is no way to add your own, turn on <strong>Developer mode</strong> under <em>Advanced</em> (on business plans an admin may need to allow it).</li>
          <li>Create a connector named <strong>Outbound</strong> with this address, and OAuth as the sign-in: {address}</li>
          {signIn}
          <li>In a chat, choose Outbound from the tools (<strong>+</strong>) menu and ask a question.</li>
        </>
      ) : noSignIn;
    case "claude-code":
      return (
        <>
          <li>In a terminal, run: <Copyable text={claudeCodeCommand(url)} label="Copy the Claude Code command" /></li>
          {oauth ? (
            <>
              <li>In Claude Code, type <code className="font-mono">/mcp</code>, choose <strong>outbound</strong> and <strong>Authenticate</strong>.</li>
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
            <InstallLink href={cursorLink(url)} label="Add to Cursor" /> (or add this address under <strong>Settings → MCP</strong>: {address})
          </li>
          {oauth ? (
            <>
              <li>Cursor shows Outbound as needing sign-in: press <strong>Connect</strong>.</li>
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
            <InstallLink href={vscodeLink(url)} label="Add to VS Code" /> (or run <em>MCP: Add Server</em>, choose HTTP, and paste {address})
          </li>
          {oauth ? (
            <>
              <li>Start the server when VS Code asks, and allow it to sign in.</li>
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
