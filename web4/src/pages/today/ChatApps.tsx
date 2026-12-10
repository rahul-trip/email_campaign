/**
 * A one-time suggestion on Today: ask about the workspace from Claude, ChatGPT or Gemini. Only for
 * workspace admins (only they can connect an app), only while the server offers it and they have
 * no connected app and no token, and gone for good once dismissed in this browser.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { isViewing, useCurrent } from "../../app/session";
import { useMode } from "../../mode/ModeContext";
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
  const { words } = useMode();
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
  return (
    <p data-testid="chat-apps-nudge" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-small text-muted">
      <Link to="/settings" search={{ tab: "chat" } as never} className={LINK}>
        Ask about your {words.records.toLowerCase()} from a chat app
      </Link>
      <button type="button" onClick={dismiss} className="min-h-8 rounded-md hover:text-ink">
        Not now
      </button>
    </p>
  );
}
