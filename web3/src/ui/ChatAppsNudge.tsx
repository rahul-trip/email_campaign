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
  return (
    <section data-testid="chat-apps-nudge">
    <Card className="flex flex-wrap items-center gap-4 p-4">
      <MessageSquare className="size-5 text-primary" aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="font-semibold text-ink">Ask about your {workspace.kind === "job_seeker" ? "companies" : "leads"} from Claude, ChatGPT or Gemini</div>
        <div className="text-small text-muted">Connect your chat app once, then ask “what's waiting for me?” or “why did this {workspace.kind === "job_seeker" ? "company" : "lead"} stop?” without opening Outbound.</div>
      </div>
      <Link to="/settings" search={{ tab: "integrations" }} className={buttonClass(workspace.kind === "job_seeker" ? "secondary" : "primary", "sm")}>
        Connect a chat app
      </Link>
      <Button variant="secondary" size="sm" onClick={dismiss}>
        Not now
      </Button>
    </Card>
    </section>
  );
}
