import type { Schemas } from "../api/client";
import { ago } from "../lib/format";

type Message = Schemas["ConversationMessageOut"];

/**
 * One conversation's messages, oldest first. The person's words sit in a soft box; the team's in an
 * outlined one, always signed "Outbound team" (a person never sees a staff member's name).
 */
export function ConversationThread({ messages, person = "You" }: { messages: Message[]; person?: string }) {
  if (!messages.length) return <p className="text-small text-muted">No message was written with this request.</p>;
  return (
    <ol className="space-y-3" aria-label="Messages">
      {messages.map((m) => (
        <li key={m.id}>
          <div className="mb-1 text-label font-semibold text-muted">
            {m.from_staff ? "Outbound team" : person} · <time dateTime={m.created_at} title={new Date(m.created_at).toLocaleString()}>{ago(m.created_at)}</time>
          </div>
          <p className={m.from_staff ? "rounded-xl border border-line-strong bg-surface px-4 py-3 text-body whitespace-pre-wrap text-ink" : "rounded-xl bg-surface-2 px-4 py-3 text-body whitespace-pre-wrap text-ink"}>{m.body}</p>
        </li>
      ))}
    </ol>
  );
}
