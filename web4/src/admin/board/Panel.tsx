/**
 * The side panel of one notice-board item. Each kind has its own controls: credits a grant amount,
 * more time the new end date, a new workspace its name and kind, an invite its approval, feedback the
 * screenshot and page details, a platform notice its advice and no reply box. Actions go through the
 * Undo toast (`queue`); a reply is sent at once and stays in the thread.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, X } from "lucide-react";
import { useEffect, useState, type ReactNode, type RefObject } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { kindLabel, useDraft, type ConversationItem } from "../../lib/conversations";
import { ago, shortDay } from "../../lib/format";
import { cx } from "../../lib/cx";
import { DICTIONARY } from "../../mode/dictionary";
import { ConversationStatus, KindChip } from "../../ui/ConversationStatus";
import { ConversationThread } from "../../ui/ConversationThread";
import { Button } from "../../ui/core";
import { Field, Input, Select, inputClass } from "../../ui/form";
import { ConfirmDialog } from "../../ui/overlay";
import { KindOptions, Problem, type Kind } from "../kit";
import { A } from "../nav";
import { accessLine, approveInvite, approveWorkspace, close, extend, extendedBy, grant, planLine, useCustomers } from "./actions";
import type { Deferred } from "./undo";

type Detail = Schemas["AdminConversationOut"];

const GRANT_STEPS = [500, 2000, 5000];
const EXTEND_STEPS = [7, 30, 90];
const day = (d: Date) => shortDay(d.toISOString());
const toInput = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const fromInput = (value: string): Date | null => (value ? new Date(`${value}T23:59:59`) : null);

/** Quick replies fill the reply box; staff edit before sending. */
function quickReplies(item: ConversationItem, until?: Date | null): { label: string; text: string }[] {
  if (item.kind === "credits") return [{ label: "Added, enjoy", text: "Added, enjoy! Write back here if you need more." }];
  if (item.kind === "more_time" && until) return [{ label: `Extended to ${day(until)}`, text: `Extended to ${day(until)}. Enjoy the extra time.` }];
  if (item.kind === "feedback")
    return [
      { label: "Thanks, we're on it", text: "Thanks, we're on it. We'll write back here when it's fixed." },
      { label: "Fixed, please try again", text: "Fixed, please try again and tell us here if it still happens." },
    ];
  return [{ label: "Thanks, we're on it", text: "Thanks, we're on it. We'll write back here soon." }];
}

export function BoardPanel({ item, queue, replyRef, onClose }: { item: ConversationItem; queue: (d: Deferred) => void; replyRef?: RefObject<HTMLTextAreaElement | null>; onClose?: () => void }) {
  const customers = useCustomers();
  const customer = item.workspace_id ? customers.get(item.workspace_id) : undefined;
  const detail = useQuery({
    queryKey: ["admin", "conversation", item.id],
    queryFn: () => ok(client.GET("/api/admin/conversations/{conversation_id}", { params: { path: { conversation_id: item.id } } })),
    enabled: item.type === "conversation",
  });
  const d = detail.data;
  return (
    <section aria-label="Selected item" className="card space-y-4 p-5">
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <KindChip label={kindLabel(item)} />
            <span className="text-small text-muted">{item.title}</span>
          </div>
          <h2 className="text-heading font-semibold break-words text-ink">{item.type === "conversation" ? (item.workspace_name ?? d?.person ?? "A person") : item.title}</h2>
          {item.type === "conversation" && d?.person && <p className="font-mono text-small break-all text-muted">{d.person}</p>}
          {customer && <p className="mt-1 text-small text-muted">{item.kind === "more_time" ? accessLine(customer) : planLine(customer)}</p>}
          {item.workspace_id && (
            <A to="/customers/$id" params={{ id: item.workspace_id }} className="mt-1 inline-flex items-center gap-1 text-small font-semibold text-primary hover:underline">
              Open customer <ExternalLink className="size-3.5" aria-hidden />
            </A>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <ConversationStatus status={item.status} />
          {onClose && (
            <button type="button" onClick={onClose} aria-label="Close the panel" className="inline-flex size-8 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink lg:hidden">
              <X className="size-4" aria-hidden />
            </button>
          )}
        </div>
      </header>
      {item.type === "issue" && <IssueBody item={item} queue={queue} />}
      {item.type === "invite" && <InviteBody item={item} queue={queue} />}
      {item.type === "conversation" && (detail.isError ? <Problem error={detail.error} /> : !d ? <p className="text-small text-muted" role="status">Opening…</p> : <ConversationBody key={item.id} item={item} d={d} queue={queue} replyRef={replyRef} />)}
    </section>
  );
}

// ------------------------------------------------------------------ a person's conversation

function ConversationBody({ item, d, queue, replyRef }: { item: ConversationItem; d: Detail; queue: (d: Deferred) => void; replyRef?: RefObject<HTMLTextAreaElement | null> }) {
  const queryClient = useQueryClient();
  const customers = useCustomers();
  const customer = item.workspace_id ? customers.get(item.workspace_id) : undefined;
  const [text, setText, clearText] = useDraft(`board.${item.id}`);
  const [amount, setAmount] = useState(item.credits ?? 500);
  const [until, setUntil] = useState<string>(() => toInput(extendedBy(customer, 30)));
  // The customer's row arrives after the panel opens: start the date from their real end of access.
  useEffect(() => {
    if (customer) setUntil(toInput(extendedBy(customer, 30)));
  }, [customer?.access_until]); // eslint-disable-line react-hooks/exhaustive-deps
  const [dismissing, setDismissing] = useState(false);
  const closed = item.status === "done";
  const reply = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/conversations/{conversation_id}/reply", { params: { path: { conversation_id: item.id } }, body: { body: text.trim() } })),
    onSuccess: () => {
      clearText();
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  const date = fromInput(until);
  const and = text.trim() ? " and send" : "";

  let controls: ReactNode = null;
  let primary: ReactNode = (
    <Button variant="primary" busy={reply.isPending} disabled={!text.trim()} disabledReason="Write a reply first." onClick={() => reply.mutate()}>
      Send reply
    </Button>
  );
  if (!closed && item.kind === "credits") {
    controls = (
      <Field label="Grant credits">
        {(p) => (
          <div className="flex flex-wrap items-center gap-2">
            <Input {...p} type="number" min={1} step={100} value={amount} onChange={(e) => setAmount(Math.max(0, Math.round(Number(e.target.value))))} className="w-32" />
            {GRANT_STEPS.map((n) => (
              <Step key={n} on={amount === n} onClick={() => setAmount(n)}>
                +{n.toLocaleString()}
              </Step>
            ))}
          </div>
        )}
      </Field>
    );
    primary = (
      <Button variant="primary" disabled={amount < 1 || !item.workspace_id} disabledReason="Enter how many credits." onClick={() => (clearText(), queue(grant(item, amount, text)))}>
        Grant {amount.toLocaleString()} credits{and}
      </Button>
    );
  } else if (!closed && item.kind === "more_time") {
    controls = (
      <Field label="Extend access">
        {(p) => (
          <div className="flex flex-wrap items-center gap-2">
            <Input {...p} type="date" value={until} onChange={(e) => setUntil(e.target.value)} className="w-44" />
            {EXTEND_STEPS.map((n) => {
              const value = toInput(extendedBy(customer, n));
              return (
                <Step key={n} on={until === value} onClick={() => setUntil(value)}>
                  +{n} days
                </Step>
              );
            })}
          </div>
        )}
      </Field>
    );
    primary = (
      <Button variant="primary" disabled={!date || !item.workspace_id} disabledReason="Choose the new end date." onClick={() => date && (clearText(), queue(extend(item, date, text)))}>
        {date ? `Extend to ${day(date)}${and}` : "Extend"}
      </Button>
    );
  } else if (!closed && item.kind === "new_workspace") {
    controls = <NewWorkspace item={item} d={d} queue={queue} />;
    primary = null;
  }

  return (
    <>
      {item.kind === "feedback" && <Feedback d={d} />}
      <ConversationThread messages={d.messages} person={d.person ? "They" : "The person"} />
      {closed && (
        <p className="text-small text-muted">
          Closed {d.closed_at ? `on ${shortDay(d.closed_at)}` : ""}
          {d.dismiss_reason ? ` · dismissed: “${d.dismiss_reason}”` : ""}. A reply opens it again.
        </p>
      )}
      {controls}
      <div className="space-y-2">
        <QuickReplies options={quickReplies(item, date)} onPick={setText} />
        <Field label="Reply" hint="The person gets this in their bell and by email.">
          {(p) => <textarea {...p} ref={replyRef} className={cx(inputClass, "min-h-24 py-2 leading-relaxed")} maxLength={4000} placeholder="Write a reply…" value={text} onChange={(e) => setText(e.target.value)} />}
        </Field>
        <Problem error={reply.error} />
      </div>
      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-4">
        <div className="flex flex-wrap gap-2">
          {primary}
          {primary && item.kind !== "feedback" && item.kind !== "question" && text.trim() && (
            <Button variant="secondary" busy={reply.isPending} onClick={() => reply.mutate()}>
              Only send the reply
            </Button>
          )}
        </div>
        {!closed && (
          <div className="flex gap-1">
            {(item.kind === "feedback" || item.kind === "question") && (
              <Button variant="tertiary" onClick={() => queue(close([item], "done"))}>
                Mark done
              </Button>
            )}
            <Button variant="tertiary" onClick={() => setDismissing(true)}>
              Dismiss…
            </Button>
          </div>
        )}
      </footer>
      <DismissDialog open={dismissing} onCancel={() => setDismissing(false)} onConfirm={(reason) => (setDismissing(false), queue(close([item], "dismiss", reason)))} />
    </>
  );
}

function NewWorkspace({ item, d, queue }: { item: ConversationItem; d: Detail; queue: (d: Deferred) => void }) {
  const data = d.data as { name?: string; website?: string; kind?: Kind };
  const [name, setName] = useState(data.name ?? "");
  const [kind, setKind] = useState<Kind | "">(data.kind ?? "");
  return (
    <div className="space-y-3 rounded-xl border border-line p-4">
      <p className="text-small text-muted">Their workspace was deleted. This makes a new, empty one with them as its admin.</p>
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Workspace name" className="w-64">
          {(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Field label="Kind">
          {(p) => (
            <Select {...p} value={kind} onChange={(e) => setKind(e.target.value as Kind | "")}>
              {!kind && <option value="">Choose…</option>}
              <KindOptions />
            </Select>
          )}
        </Field>
      </div>
      <Button variant="primary" disabled={!name.trim() || !kind} disabledReason="Name it and choose its kind." onClick={() => kind && queue(approveWorkspace(item, { name: name.trim(), kind, website: kind === "seller" ? (data.website ?? "") : "" }))}>
        Make the workspace
      </Button>
    </div>
  );
}

/** The screenshot, large, with the box the person drew, and what the app knew about the page. */
function Feedback({ d }: { d: Detail }) {
  const data = d.data as { page?: string; chip?: string | null; browser?: string; viewport?: string; app_version?: string; errors?: { request_id: string; status: number }[]; highlight?: { x: number; y: number; w: number; h: number } };
  const box = data.highlight;
  const errors = data.errors ?? [];
  return (
    <div className="space-y-3">
      {data.chip && <KindChip label={data.chip} />}
      {d.screenshot_url && (
        <figure className="relative overflow-hidden rounded-xl border border-line bg-surface-2">
          <a href={d.screenshot_url} target="_blank" rel="noreferrer" aria-label="Open the screenshot full size">
            <img src={d.screenshot_url} alt="What the person saw" className="block w-full" />
          </a>
          {box && <span aria-hidden className="pointer-events-none absolute rounded-md border-2 border-primary" style={{ left: `${box.x * 100}%`, top: `${box.y * 100}%`, width: `${box.w * 100}%`, height: `${box.h * 100}%` }} />}
          {box && <figcaption className="sr-only">The person marked part of the screen.</figcaption>}
        </figure>
      )}
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 border-y border-line py-2 text-small">
        <dt className="text-muted">Page</dt>
        <dd className="font-mono break-all text-ink">{data.page || "Not known"}</dd>
        <dt className="text-muted">Browser</dt>
        <dd className="break-words text-ink">{data.browser || "Not known"}</dd>
        <dt className="text-muted">Screen</dt>
        <dd className="tnum text-ink">{data.viewport || "Not known"}</dd>
        <dt className="text-muted">App version</dt>
        <dd className="font-mono text-ink">{data.app_version || "Not known"}</dd>
        <dt className="text-muted">Recent errors</dt>
        <dd className="text-ink">{errors.length === 0 ? "None" : errors.map((e) => `${e.status} (${e.request_id || "no id"})`).join(", ")}</dd>
      </dl>
    </div>
  );
}

// ------------------------------------------------------------------ invite and platform

function InviteBody({ item, queue }: { item: ConversationItem; queue: (d: Deferred) => void }) {
  const invites = useQuery({ queryKey: ["admin", "invite-requests", "open"], queryFn: () => ok(client.GET("/api/admin/invite-requests")) });
  const r = invites.data?.find((i) => i.id === item.id);
  const [dismissing, setDismissing] = useState(false);
  if (invites.isError) return <Problem error={invites.error} />;
  if (!r) return <p className="text-small text-muted" role="status">{invites.data ? "This request was already decided." : "Opening…"}</p>;
  const known = r.already_user ? "They already have an account." : r.already_invited ? "They already have an invitation waiting." : "No account or invitation yet.";
  return (
    <>
      <div className="space-y-1">
        <p className="text-body font-semibold text-ink">{r.name}</p>
        <p className="font-mono text-small break-all text-muted">{r.email}</p>
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <KindChip label={r.kind === "job_seeker" ? DICTIONARY.job.name : DICTIONARY.customer.name} />
          {r.website && <span className="font-mono text-small text-muted">{r.website}</span>}
        </div>
        <p className="text-small text-muted">Asked {ago(r.created_at)} · {known}</p>
      </div>
      {r.note && <p className="rounded-xl bg-surface-2 px-4 py-3 text-body whitespace-pre-wrap text-ink">{r.note}</p>}
      <footer className="space-y-2 border-t border-line pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button variant="primary" disabled={r.already_user} disabledReason="They already have an account." onClick={() => queue(approveInvite(item, r.email))}>
            Approve and send invitation
          </Button>
          <Button variant="tertiary" onClick={() => setDismissing(true)}>
            Dismiss…
          </Button>
        </div>
        <p className="text-small text-muted">They get an email with a link that works for 7 days. No workspace is made until they start one.</p>
      </footer>
      <DismissDialog open={dismissing} onCancel={() => setDismissing(false)} onConfirm={(reason) => (setDismissing(false), queue(close([item], "dismiss", reason)))} />
    </>
  );
}

function IssueBody({ item, queue }: { item: ConversationItem; queue: (d: Deferred) => void }) {
  // The board row has the advice and counts; the model and step come from the notice list.
  const notices = useQuery({ queryKey: ["admin", "notice-board"], queryFn: () => ok(client.GET("/api/admin/notice-board")) });
  const n = notices.data?.find((x) => x.id === item.id);
  return (
    <>
      <dl className="divide-y divide-line border-y border-line text-body">
        <Fact label="Occurrences" value={<span className="tnum font-semibold">{item.count ?? n?.count ?? "Not known"}</span>} />
        <Fact label="First seen" value={new Date(item.created_at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} />
        <Fact label="Last seen" value={new Date(item.updated_at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} />
        {n?.model && <Fact label="Model" value={<span className="font-mono">{n.model}</span>} />}
        {n?.step && <Fact label="Step" value={<span className="font-mono">{n.step}</span>} />}
        {item.workspace_name && <Fact label="Customer" value={item.workspace_name} />}
      </dl>
      {item.advice && (
        <div>
          <h3 className="text-small font-semibold text-muted">What to do</h3>
          <p className="mt-1 text-body text-ink">{item.advice}</p>
          {n?.model && (
            <A to="/models" className="mt-1 inline-block text-small font-semibold text-primary hover:underline">
              Open AI models
            </A>
          )}
        </div>
      )}
      <footer className="flex justify-end border-t border-line pt-4">
        <Button variant="primary" onClick={() => queue(close([item], "dismiss"))}>
          Dismiss
        </Button>
      </footer>
    </>
  );
}

// ------------------------------------------------------------------ small pieces

const Fact = ({ label, value }: { label: string; value: ReactNode }) => (
  <div className="flex items-baseline justify-between gap-4 py-2">
    <dt className="text-muted">{label}</dt>
    <dd className="text-right text-ink">{value}</dd>
  </div>
);

function Step({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={cx("tnum inline-flex min-h-10 items-center rounded-control border px-3 text-small font-semibold transition-colors duration-150", on ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink-2 hover:bg-surface-2")}
    >
      {children}
    </button>
  );
}

function QuickReplies({ options, onPick }: { options: { label: string; text: string }[]; onPick: (text: string) => void }) {
  if (!options.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Quick replies">
      <span className="text-small font-semibold text-ink-2">Quick replies</span>
      {options.map((o) => (
        <button key={o.label} type="button" onClick={() => onPick(o.text)} className="inline-flex min-h-8 items-center rounded-full border border-line bg-surface-2 px-3 text-small font-medium text-ink hover:bg-surface-3">
          {o.label}
        </button>
      ))}
    </div>
  );
}

function DismissDialog({ open, onCancel, onConfirm }: { open: boolean; onCancel: () => void; onConfirm: (reason: string) => void }) {
  const [reason, setReason] = useState("");
  return (
    <ConfirmDialog open={open} title="Dismiss this?" confirmLabel="Dismiss" onCancel={onCancel} onConfirm={() => (onConfirm(reason.trim()), setReason(""))}>
      <p>Nothing is sent to the person. It moves to Done.</p>
      <Field label="Reason (optional)" hint="Kept in the audit log." className="mt-3">
        {(p) => <Input {...p} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />}
      </Field>
    </ConfirmDialog>
  );
}

