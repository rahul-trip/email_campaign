/**
 * A one-time suggestion on Today: ask about the workspace from Claude, ChatGPT or Gemini. Only for
 * workspace admins (only they can connect an app), only while the server offers it and they have
 * no connected app and no token, and gone for good once dismissed in this browser.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { MessageSquare } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { isViewing, useCurrent } from "../../app/session";
import { useMode } from "../../mode/ModeContext";
import { Button, buttonClass, Card } from "../../ui/core";
import { LINK } from "./parts";

const DISMISSED = "outbound.chat-apps-nudge";

const wasDismissed = () => {
  try {
    return localStorage.getItem(DISMISSED) === "1";
  } catch {
    return false;
  }
};

export function ChatAppsNudge() {
  const { workspace } = useCurrent();
  const { mode, words } = useMode();
  const admin = workspace.role === "admin" && !isViewing(workspace);
  const [dismissed, setDismissed] = useState(wasDismissed);
  const mcp = useQuery({ queryKey: ["mcp"], queryFn: () => ok(client.GET("/api/integrations/mcp")), enabled: admin && !dismissed });
  const data = mcp.data;
  if (!admin || dismissed || !data || !data.enabled || data.apps.length > 0 || data.tokens.length > 0) return null;
  const dismiss = () => {
    try {
      localStorage.setItem(DISMISSED, "1");
    } catch {
      // storage refused: it stays hidden for this visit only
    }
    setDismissed(true);
  };
  if (mode === "job")
    return (
      <p data-testid="chat-apps-nudge" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-small text-muted">
        <Link to="/settings" search={{ tab: "chat" } as never} className={LINK}>
          Ask about your companies from a chat app
        </Link>
        <button type="button" onClick={dismiss} className="min-h-8 rounded-md hover:text-ink">
          Not now
        </button>
      </p>
    );
  const records = words.records.toLowerCase();
  return (
    <Card as="section" data-testid="chat-apps-nudge" aria-labelledby="chat-apps-nudge" className="flex flex-wrap items-center gap-4 p-5 sm:p-6">
      <span className="grid size-10 shrink-0 place-items-center rounded-xl border border-line bg-surface-2 text-primary-on-soft">
        <MessageSquare className="size-5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 basis-56">
        <h2 id="chat-apps-nudge" className="text-body font-semibold text-ink">
          Ask about your {records} from Claude, ChatGPT or Gemini
        </h2>
        <p className="mt-0.5 text-small text-ink-2">Connect your chat app once, then ask “what's waiting for me?” or “why did this {words.record.toLowerCase()} stop?” without opening Outbound.</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Link to="/settings" search={{ tab: "chat" } as never} className={buttonClass("secondary", "sm")}>
          Connect a chat app
        </Link>
        <Button variant="tertiary" size="sm" onClick={dismiss}>
          Not now
        </Button>
      </div>
    </Card>
  );
}
