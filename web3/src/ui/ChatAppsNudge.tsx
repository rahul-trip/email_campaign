/**
 * A one-time suggestion on Today: connect Claude or ChatGPT. Only for workspace admins (only
 * they can connect), only until they have a connected app or a token, and gone for good once
 * dismissed in this browser.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { MessageSquare } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import { Button, Card, buttonClass } from "./compat";

const DISMISSED = "outbound.chat-apps-nudge";

export function ChatAppsNudge() {
  const { workspace } = useCurrent();
  const admin = workspace.role === "admin" && !isViewing(workspace);
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(DISMISSED) === "1");
  const mcp = useQuery({ queryKey: ["mcp"], queryFn: () => ok(client.GET("/api/integrations/mcp")), enabled: admin && !dismissed });
  const data = mcp.data;
  if (!admin || dismissed || !data || !data.enabled || data.apps.length > 0 || data.tokens.length > 0) return null;
  const dismiss = () => {
    localStorage.setItem(DISMISSED, "1");
    setDismissed(true);
  };
  if (workspace.kind === "job_seeker")
    return (
      <p data-testid="chat-apps-nudge" className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-1 text-small text-muted">
        <Link to="/settings" search={{ tab: "integrations" }} className="font-semibold text-primary hover:underline">
          Ask about your companies from a chat app
        </Link>
        <button type="button" onClick={dismiss} className="hover:text-ink">
          Not now
        </button>
      </p>
    );
  return (
    <section data-testid="chat-apps-nudge">
    <Card className="flex flex-wrap items-center gap-4 p-4">
      <MessageSquare className="size-5 text-primary" aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="font-semibold text-ink">Ask about your {"leads"} from Claude, ChatGPT or Gemini</div>
        <div className="text-small text-muted">Connect your chat app once, then ask “what's waiting for me?” or “why did this {"lead"} stop?” without opening Outbound.</div>
      </div>
      <Link to="/settings" search={{ tab: "integrations" }} className={buttonClass("primary", "sm")}>
        Connect a chat app
      </Link>
      <Button variant="secondary" size="sm" onClick={dismiss}>
        Not now
      </Button>
    </Card>
    </section>
  );
}
