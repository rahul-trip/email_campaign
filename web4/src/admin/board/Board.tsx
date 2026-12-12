/**
 * The notice board (/admin/board): what people asked the team (credits, more time, a new workspace,
 * feedback, questions, invite requests) and the platform's own notices, on two tabs. A list on the
 * left, the chosen item on the right; `?thread=<id>` opens one (the staff alert links there).
 * Actions leave the list at once behind a five-second Undo; the board asks for new counts every 30
 * seconds while the tab is visible and offers "N new" rather than moving rows under the cursor.
 */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, CircleCheck, Keyboard } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import type { ConversationItem } from "../../lib/conversations";
import { poll } from "../../lib/poll";
import { cx } from "../../lib/cx";
import { Button, PageHeader } from "../../ui/core";
import { Tabs } from "../../ui/nav";
import { InfoDialog } from "../../ui/overlay";
import { Gate } from "../kit";
import { useParam, useSetParams } from "../nav";
import { approveInvite, canBeDone, close, extend, extendedBy, grant, useCustomers } from "./actions";
import { BoardPanel } from "./Panel";
import { BoardRow, type Quick } from "./Row";
import { UndoToast, useUndo, type Deferred } from "./undo";

type Counts = Schemas["BoardCountsOut"];
type Status = "" | "waiting" | "answered" | "done";
const STATUSES: { value: Exclude<Status, "">; label: string; tone: string }[] = [
  { value: "waiting", label: "Waiting", tone: "border-attention-dot/50 bg-attention-soft text-attention" },
  { value: "answered", label: "Answered", tone: "border-working-dot/50 bg-working-soft text-working" },
  { value: "done", label: "Done", tone: "border-good-dot/50 bg-good-soft text-good" },
];
const SHOWS = [
  { value: "people", label: "All" },
  { value: "requests", label: "Requests" },
  { value: "feedback", label: "Feedback" },
] as const;

export const useBoardCounts = () => useQuery({ queryKey: ["admin", "board", "counts"], queryFn: () => ok(client.GET("/api/admin/board/counts")), ...poll.lists });

const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  (target.isContentEditable || ["TEXTAREA", "SELECT"].includes(target.tagName) || (target instanceof HTMLInputElement && !["checkbox", "radio", "button"].includes(target.type)));

/** The one quick action of a row: grant what was asked, 30 more days, approve an invite, dismiss a notice, else reply. */
export function quickFor(item: ConversationItem, customer: Schemas["CustomerRowOut"] | undefined, queue: (d: Deferred) => void, reply: () => void): Quick {
  if (item.status === "done") return null;
  if (item.type === "issue") return { label: "Dismiss", run: () => queue(close([item], "dismiss")) };
  if (item.type === "invite") return { label: "Approve", run: () => queue(approveInvite(item)) };
  if (item.kind === "credits" && item.credits && item.workspace_id) return { label: `Grant ${item.credits.toLocaleString()}`, run: () => queue(grant(item, item.credits!)) };
  if (item.kind === "more_time" && item.workspace_id) return { label: "+30 days", run: () => queue(extend(item, extendedBy(customer, 30))) };
  return { label: "Reply", run: reply };
}

export function NoticeBoardPage() {
  const queryClient = useQueryClient();
  const [tab] = useParam("tab", "people");
  const [show] = useParam("show", "people");
  const [status] = useParam("status", "");
  const [thread, setThread] = useParam("thread", "");
  // A new tab, kind or status closes the open item in the same step.
  const setParams = useSetParams();
  const platform = tab === "platform";
  const filter = platform ? "platform" : (SHOWS.find((s) => s.value === show)?.value ?? "people");
  const wanted = (platform ? "" : status) as Status;
  const list = useQuery({
    queryKey: ["admin", "board", filter, wanted],
    queryFn: () => ok(client.GET("/api/admin/board", { params: { query: { filter, status: wanted || null } } })),
  });
  const counts = useBoardCounts();
  const customers = useCustomers();
  const refresh = useCallback(() => queryClient.invalidateQueries({ queryKey: ["admin"] }), [queryClient]);
  const { queue, undo, pending, hidden } = useUndo(refresh);
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const [help, setHelp] = useState(false);
  const replyRef = useRef<HTMLTextAreaElement | null>(null);
  const rowRefs = useRef(new Map<string, HTMLButtonElement>());

  const visible = useMemo(() => (list.data ?? []).filter((i) => !hidden.has(i.id)), [list.data, hidden]);
  const inList = visible.find((i) => i.id === thread);
  // A link may name an item this list does not hold (closed, or another tab): read it on its own.
  const linked = useQuery({
    queryKey: ["admin", "conversation", thread],
    queryFn: () => ok(client.GET("/api/admin/conversations/{conversation_id}", { params: { path: { conversation_id: thread } } })),
    enabled: Boolean(thread) && Boolean(list.data) && !inList && !hidden.has(thread),
    retry: false,
  });
  const opened: ConversationItem | undefined =
    inList ??
    (linked.data && !hidden.has(thread)
      ? { type: "conversation", id: linked.data.id, kind: linked.data.kind, title: linked.data.title, workspace_id: linked.data.workspace_id, workspace_name: linked.data.workspace_name, status: linked.data.status, created_at: linked.data.created_at, updated_at: linked.data.updated_at, age_seconds: 0, has_screenshot: linked.data.has_screenshot, messages: linked.data.messages.length }
      : visible[0]);

  // "N new": counts taken when the list last loaded, against the counts now.
  const [base, setBase] = useState<Counts | null>(null);
  useEffect(() => {
    setBase(null);
    void counts.refetch();
  }, [list.dataUpdatedAt]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!base && counts.data && list.dataUpdatedAt && counts.dataUpdatedAt >= list.dataUpdatedAt) setBase(counts.data);
  }, [base, counts.data, counts.dataUpdatedAt, list.dataUpdatedAt]);
  const fresh = base && counts.data ? Math.max(0, platform ? counts.data.platform_open - base.platform_open : counts.data.people_waiting - base.people_waiting) : 0;

  /** Act on an item, then open the next one in the list. */
  const act = useCallback(
    (d: Deferred) => {
      const at = visible.findIndex((i) => i.id === opened?.id);
      const left = visible.filter((i) => !d.ids.includes(i.id));
      if (opened && d.ids.includes(opened.id)) setThread(left[Math.min(Math.max(at, 0), left.length - 1)]?.id ?? "");
      setPicked((all) => new Set([...all].filter((id) => !d.ids.includes(id))));
      queue(d);
    },
    [visible, opened, queue, setThread],
  );
  const openReply = useCallback(
    (item: ConversationItem) => {
      setThread(item.id);
      // The panel renders the reply box once the thread has loaded.
      window.setTimeout(() => replyRef.current?.focus(), 150);
      window.setTimeout(() => replyRef.current?.focus(), 600);
    },
    [setThread],
  );

  // Keyboard: j/k move, Enter opens, r reply, e done, ? the list. Never while typing or in a dialog.
  const focused = useRef(-1);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target) || document.querySelector("dialog[open]")) return;
      // The row the keyboard is on, else the one open.
      const at = focused.current >= 0 && focused.current < visible.length ? focused.current : visible.findIndex((i) => i.id === opened?.id);
      const target = visible[at] ?? opened;
      const move = (to: number) => {
        const next = visible[Math.min(Math.max(to, 0), visible.length - 1)];
        if (!next) return;
        focused.current = visible.indexOf(next);
        rowRefs.current.get(next.id)?.focus();
      };
      // Enter on a button or link is that control's own; on the page it opens the row the keyboard is on.
      const onPage = e.target === document.body || (e.target instanceof HTMLElement && e.target.id === "main");
      if (e.key === "j") move(at + 1);
      else if (e.key === "k") move(at - 1);
      else if (e.key === "Enter" && onPage && target) setThread(target.id);
      else if (e.key === "r" && target?.type === "conversation") openReply(target);
      else if (e.key === "e" && target && canBeDone(target) && target.status !== "done") act(close([target], "done"));
      else if (e.key === "?") setHelp(true);
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [visible, opened, act, openReply, setThread]);

  const chosen = visible.filter((i) => picked.has(i.id));
  const doneList = wanted === "done";
  return (
    <>
      <PageHeader
        title="Notice board"
        actions={
          <Button variant="secondary" size="sm" onClick={() => setHelp(true)}>
            <Keyboard className="size-4" aria-hidden /> Shortcuts
          </Button>
        }
      />
      <Tabs
        label="Notice board"
        value={platform ? "platform" : "people"}
        onChange={(v) => {
          setParams({ tab: v === "people" ? "" : v, thread: "" });
          setPicked(new Set());
        }}
        tabs={[
          { value: "people", label: "From people", count: counts.data?.people_waiting },
          { value: "platform", label: "From the platform", count: counts.data?.platform_open },
        ]}
      />
      {!platform && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <div role="group" aria-label="Show" className="flex flex-wrap gap-1">
            {SHOWS.map((s) => (
              <button key={s.value} type="button" aria-pressed={filter === s.value} onClick={() => setParams({ show: s.value === "people" ? "" : s.value, thread: "" })} className={cx("inline-flex min-h-8 items-center rounded-lg px-3 text-small font-semibold transition-colors duration-150", filter === s.value ? "bg-primary-soft text-primary-on-soft" : "text-ink-2 hover:bg-surface-2 hover:text-ink")}>
                {s.label}
              </button>
            ))}
          </div>
          <div role="group" aria-label="Status" className="flex flex-wrap gap-1.5">
            {STATUSES.map((s) => (
              <button
                key={s.value}
                type="button"
                aria-pressed={status === s.value}
                onClick={() => (setParams({ status: status === s.value ? "" : s.value, thread: "" }), setPicked(new Set()))}
                className={cx("inline-flex min-h-8 items-center gap-1.5 rounded-full border px-3 text-small font-semibold transition-colors duration-150", status === s.value ? s.tone : "border-line-strong bg-surface text-ink-2 hover:bg-surface-2")}
              >
                {status === s.value && <CircleCheck className="size-3.5" aria-hidden />}
                {s.label}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="mt-4">
        <Gate query={list} rows={4}>
          {() => (
            <div className={cx("grid items-start gap-4", opened && "lg:grid-cols-[minmax(20rem,5fr)_minmax(0,6fr)]")}>
              <div className="min-w-0">
                {fresh > 0 && (
                  <div className="mb-2 flex justify-center">
                    <button type="button" onClick={() => void refresh()} className="inline-flex min-h-8 items-center gap-1 rounded-full border border-line-strong bg-surface px-3 text-small font-semibold text-ink shadow-1 hover:bg-surface-2">
                      <ArrowUp className="size-4" aria-hidden /> {fresh} new
                    </button>
                  </div>
                )}
                {visible.length === 0 ? (
                  <Empty platform={platform} status={wanted} />
                ) : (
                  <>
                    {chosen.length > 0 && (
                      <div className="mb-2 flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface-2 px-4 py-2 text-small" role="toolbar" aria-label="Selected items">
                        <span className="font-semibold text-ink">{chosen.length} selected</span>
                        <Button size="sm" variant="secondary" disabled={!chosen.every(canBeDone)} disabledReason="An invite is approved or dismissed, not marked done." onClick={() => act(close(chosen, "done"))}>
                          Mark done
                        </Button>
                        <Button size="sm" variant="secondary" onClick={() => act(close(chosen, "dismiss"))}>
                          Dismiss
                        </Button>
                        <Button size="sm" variant="tertiary" onClick={() => setPicked(new Set())}>
                          Clear
                        </Button>
                      </div>
                    )}
                    <ul className="overflow-hidden rounded-xl border border-line bg-surface" aria-label={platform ? "Platform notices" : "From people"}>
                      {visible.map((item) => (
                        <BoardRow
                          key={item.id}
                          ref={(el) => {
                            if (el) rowRefs.current.set(item.id, el);
                            else rowRefs.current.delete(item.id);
                          }}
                          item={item}
                          open={item.id === opened?.id}
                          onOpen={() => {
                            focused.current = visible.indexOf(item);
                            setThread(item.id);
                          }}
                          closed={doneList}
                          quick={quickFor(item, item.workspace_id ? customers.get(item.workspace_id) : undefined, act, () => openReply(item))}
                          onDone={item.type === "conversation" && item.status !== "done" ? () => act(close([item], "done")) : undefined}
                          checked={picked.has(item.id)}
                          onCheck={doneList ? undefined : (on) => setPicked((all) => (on ? new Set([...all, item.id]) : new Set([...all].filter((id) => id !== item.id))))}
                        />
                      ))}
                    </ul>
                  </>
                )}
              </div>
              {opened && (
                <div className="min-w-0 lg:sticky lg:top-[100px]">
                  <BoardPanel key={opened.id} item={opened} queue={act} replyRef={replyRef} onClose={() => setThread("")} />
                </div>
              )}
            </div>
          )}
        </Gate>
      </div>
      <UndoToast pending={pending} onUndo={undo} />
      <InfoDialog open={help} title="Keyboard shortcuts" onClose={() => setHelp(false)}>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
          {[
            ["j / k", "Next / previous item"],
            ["Enter", "Open the item"],
            ["r", "Reply to it"],
            ["e", "Mark it done"],
            ["?", "This list"],
          ].map(([key, what]) => (
            <div key={key} className="contents">
              <dt>
                <kbd className="rounded-md border border-line-strong bg-surface-2 px-1.5 font-mono text-small">{key}</kbd>
              </dt>
              <dd>{what}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-small text-muted">They never fire while you are typing in a box.</p>
      </InfoDialog>
    </>
  );
}

/** Nothing open: say so, and show what was closed lately, with who closed it and when. */
function Empty({ platform, status }: { platform: boolean; status: Status }) {
  const recent = useQuery({
    queryKey: ["admin", "board", "people", "done"],
    queryFn: () => ok(client.GET("/api/admin/board", { params: { query: { filter: "people", status: "done" } } })),
    enabled: !platform && status === "",
  });
  const [thread, setThread] = useParam("thread", "");
  const line = platform ? "No platform notices. Problems inside the platform will appear here." : status ? `Nothing ${status === "done" ? "done yet" : `is ${status}`}.` : "Nothing needs you. New requests will appear here.";
  const done = (recent.data ?? []).slice(0, 10);
  return (
    <div className="space-y-4">
      <p className="card flex items-center gap-2 px-4 py-3 text-body text-ink-2" role="status">
        <CircleCheck className="size-5 shrink-0 text-good" aria-hidden />
        {line}
      </p>
      {done.length > 0 && (
        <section aria-label="Recently done">
          <h2 className="mb-2 text-small font-semibold text-muted">Recently done</h2>
          <ul className="overflow-hidden rounded-xl border border-line bg-surface">
            {done.map((item) => (
              <BoardRow key={item.id} item={item} open={item.id === thread} onOpen={() => setThread(item.id)} closed />
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
