/**
 * A one-time card on Your desk: ask about the workspace from Claude, ChatGPT or Gemini (Stitch
 * screen "desk seller chat card"). It sits at the foot of the side column, so it never outranks the
 * day's work. Only for workspace admins, only while the server offers chat apps and the workspace
 * has no connected app and no token, and gone for good once dismissed (× or Not now) in this browser.
 */
import { Link } from "@tanstack/react-router";
import { MessageSquare, X } from "lucide-react";
import { DESK_CARD_KEY, recordNudge, useChatAppsNudge } from "../../lib/chatApps";
import { useMode } from "../../mode/ModeContext";
import { Button, buttonClass, Card } from "../../ui/core";
import { NewChip } from "../../ui/NewChip";

export function ChatAppsNudge() {
  const { words, mode } = useMode();
  const { show, dismiss } = useChatAppsNudge(DESK_CARD_KEY);
  if (!show) return null;
  const questions = ["What needs me today?", mode === "job" ? "Go through my best matches and tell me what to do next." : "Go through my hot leads and tell me what to do next."];
  return (
    <Card as="section" aria-labelledby="chat-apps-nudge-title" data-testid="chat-apps-nudge" className="p-5 sm:p-6">
      <div className="flex items-start justify-between gap-3">
        <NewChip />
        <Button variant="tertiary" size="sm" aria-label="Dismiss" onClick={dismiss} className="-mt-1 -mr-2 min-w-8 px-0">
          <X className="size-4" aria-hidden />
        </Button>
      </div>
      <h2 id="chat-apps-nudge-title" className="mt-3 text-heading font-semibold text-ink">
        Ask about your {words.records.toLowerCase()} from a chat app
      </h2>
      <p className="mt-2 text-body text-ink-2">Connect Claude, ChatGPT or Gemini, then ask:</p>
      <ul className="mt-3 space-y-2">
        {questions.map((q) => (
          <li key={q} className="flex items-start gap-2 text-body text-ink">
            <MessageSquare className="mt-1 size-4 shrink-0 text-ink-2" aria-hidden />
            <span>“{q}”</span>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Link to="/settings" search={{ tab: "chat" } as never} onClick={() => recordNudge("desk_card")} className={buttonClass("secondary")}>
          Connect a chat app
        </Link>
        <Button variant="tertiary" onClick={dismiss}>
          Not now
        </Button>
      </div>
      <p className="mt-4 text-small text-muted">For workspace admins. Read-only mode available.</p>
    </Card>
  );
}
