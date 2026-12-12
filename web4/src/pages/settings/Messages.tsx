/**
 * Settings → Messages: a person's own requests, feedback and questions to the Outbound team, and the
 * team's answers. A simple thread, not live chat: the team's replies arrive here, in the bell and by
 * email, always signed "Outbound team". `?thread=<id>` opens one (the bell and the emails link there).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { useCurrent } from "../../app/session";
import { askedOn, useDraft, useMyConversations, type ConversationItem } from "../../lib/conversations";
import { ago } from "../../lib/format";
import { cx } from "../../lib/cx";
import { ConversationStatus } from "../../ui/ConversationStatus";
import { ConversationThread } from "../../ui/ConversationThread";
import { Block, Button, ErrorState } from "../../ui/core";
import { Field, Textarea } from "../../ui/form";
import { FormDialog, useSendRequest } from "./requests";
import { Problem } from "./parts";

const FILTERS = [
  { value: "", label: "All" },
  { value: "waiting", label: "Waiting" },
  { value: "answered", label: "Answered" },
  { value: "done", label: "Done" },
] as const;

/** The second line of a row: what was asked, or when. */
function subline(c: ConversationItem): string {
  if (c.kind === "credits" && c.credits) return `You asked for ${c.credits.toLocaleString()} · ${ago(c.created_at)}`;
  return `${askedOn(c.created_at)} · ${c.messages === 1 ? "1 message" : `${c.messages} messages`}`;
}

export function MessagesTab() {
  const { workspace } = useCurrent();
  const mine = useMyConversations();
  const { thread = "" } = useSearch({ strict: false }) as { thread?: string };
  const navigate = useNavigate();
  const open = (id: string) => void navigate({ to: "/settings", search: { tab: "messages", ...(id && { thread: id }) } as never, replace: true });
  const [filter, setFilter] = useState<string>("");
  const [asking, setAsking] = useState(false);
  const all = mine.data ?? [];
  const shown = filter ? all.filter((c) => c.status === filter) : all;
  const chosen = all.find((c) => c.id === thread) ?? shown[0];
  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-title font-semibold text-ink">Messages</h2>
          <p className="mt-1 text-body text-muted">Your requests and questions to the Outbound team, and their answers.</p>
        </div>
        <Button variant="primary" onClick={() => setAsking(true)}>
          Ask the team
        </Button>
      </header>
      {mine.isError ? (
        <ErrorState onRetry={() => void mine.refetch()} />
      ) : !mine.data ? (
        <Block className="h-64" />
      ) : all.length === 0 ? (
        <p className="card px-5 py-4 text-body text-muted">Nothing yet. When you ask for credits or more time, send feedback or ask the team a question, it shows here with the answer.</p>
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-[minmax(16rem,2fr)_minmax(0,3fr)]">
          <div className="card min-w-0 overflow-hidden p-0">
            <div role="group" aria-label="Show" className="flex flex-wrap gap-1 border-b border-line px-3 py-2">
              {FILTERS.map((f) => (
                <button key={f.value} type="button" aria-pressed={filter === f.value} onClick={() => setFilter(f.value)} className={cx("inline-flex min-h-8 items-center rounded-lg px-2.5 text-small font-semibold", filter === f.value ? "bg-primary-soft text-primary-on-soft" : "text-ink-2 hover:bg-surface-2 hover:text-ink")}>
                  {f.label}
                </button>
              ))}
            </div>
            {shown.length === 0 ? (
              <p className="px-4 py-3 text-small text-muted">None {FILTERS.find((f) => f.value === filter)?.label.toLowerCase()}.</p>
            ) : (
              <ul aria-label="Your conversations">
                {shown.map((c) => {
                  const on = c.id === chosen?.id;
                  return (
                    <li key={c.id} className="border-b border-line last:border-b-0">
                      <button type="button" aria-current={on ? "true" : undefined} onClick={() => open(c.id)} className={cx("relative block w-full px-4 py-3 text-left", on ? "bg-primary-soft before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-primary" : "hover:bg-surface-2")}>
                        <span className="flex items-center gap-2">
                          <span className="min-w-0 flex-1 truncate text-body font-semibold text-ink">{c.title}</span>
                          <ConversationStatus status={c.status} />
                        </span>
                        <span className="mt-0.5 block truncate text-small text-muted">
                          {subline(c)}
                          {c.workspace_id && c.workspace_id !== workspace.id && c.workspace_name ? ` · ${c.workspace_name}` : ""}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
          {chosen && <Thread key={chosen.id} item={chosen} />}
        </div>
      )}
      <AskTheTeam open={asking} onClose={() => setAsking(false)} onSent={() => open("")} />
    </div>
  );
}

function Thread({ item }: { item: ConversationItem }) {
  const queryClient = useQueryClient();
  const thread = useQuery({ queryKey: ["my-conversation", item.id], queryFn: () => ok(client.GET("/api/me/conversations/{conversation_id}", { params: { path: { conversation_id: item.id } } })) });
  const [text, setText, clear] = useDraft(`messages.${item.id}`);
  const reply = useMutation({
    mutationFn: () => ok(client.POST("/api/me/conversations/{conversation_id}/messages", { params: { path: { conversation_id: item.id } }, body: { body: text.trim() } })),
    onSuccess: (updated) => {
      clear();
      queryClient.setQueryData(["my-conversation", item.id], updated);
      void queryClient.invalidateQueries({ queryKey: ["my-conversations"] });
    },
  });
  return (
    <section className="card min-w-0 p-0" aria-label={item.title}>
      <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
        <h3 className="min-w-0 text-heading font-semibold break-words text-ink">{item.title}</h3>
        <ConversationStatus status={thread.data?.status ?? item.status} />
      </header>
      <div className="px-5 py-4">{thread.isError ? <ErrorState onRetry={() => void thread.refetch()} /> : !thread.data ? <Block className="h-24" /> : <ConversationThread messages={thread.data.messages} />}</div>
      <form
        className="space-y-2 border-t border-line px-5 py-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) reply.mutate();
        }}
      >
        <Field label="Write back" hint={(thread.data?.status ?? item.status) === "done" ? "This is closed. Writing back opens it again." : "A simple thread, not live chat. The team answers here and by email."}>
          {(p) => <Textarea {...p} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} className="min-h-20" />}
        </Field>
        <Problem error={reply.error} />
        <div className="flex justify-end">
          <Button type="submit" variant="secondary" busy={reply.isPending} disabled={!text.trim()} disabledReason="Write something first.">
            Send
          </Button>
        </div>
      </form>
    </section>
  );
}

function AskTheTeam({ open, onClose, onSent }: { open: boolean; onClose: () => void; onSent: () => void }) {
  const [text, setText, clear] = useDraft("ask-the-team");
  const send = useSendRequest(() => {
    clear();
    onClose();
    onSent();
  });
  return (
    <FormDialog open={open} title="Ask the team" intro="A question, an idea or something that is not working. The team answers here and by email." sendLabel="Send" busy={send.isPending} canSend={Boolean(text.trim())} onClose={onClose} onSend={() => send.mutate({ kind: "question", text: text.trim() })}>
      <Field label="Your question">
        {(p) => <Textarea {...p} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} autoFocus />}
      </Field>
      <Problem error={send.error} />
    </FormDialog>
  );
}
