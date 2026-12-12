import { useQuery } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../api/client";
import { useCurrent } from "../app/session";
import { useMode } from "../mode/ModeContext";
import { Button, buttonClass, Empty, ErrorState, PageHeader } from "../ui/core";
import { MasterDetail } from "../ui/nav";
import { ListRail, ListToggle, useListShown } from "../ui/ListToggle";
import { RewritingNote } from "./review/Rewriting";
import { useToast } from "../ui/overlay";
import type { ReviewItem } from "../lib/cards";
import { DraftPanel } from "./review/Panel";
import { matchesOnly, NarrowChips, ONLY, Queue, QueueSkeleton, ReviewedToday, type Reviewed, type Sort } from "./review/Queue";
import { readSkipped, useWide, writeSkipped } from "./review/local";
import { poll } from "../lib/poll";
import { choose, keep, readKept } from "../lib/listState";

const SORTS: readonly Sort[] = ["fit", "oldest", "newest"];

/**
 * To approve: the drafts waiting for a person, best fit first. Wide screens split into the queue and
 * the chosen draft; narrow ones show one draft at a time. The chosen draft is in the address
 * (`?message=`), so a reload or a shared link lands on the same one.
 */
export function ReviewPage() {
  const { words } = useMode();
  const { workspace } = useCurrent();
  const toast = useToast();
  const navigate = useNavigate();
  const wide = useWide();
  const list = useListShown("review");
  const {
    message,
    sort: sortParam,
    only: onlyParam,
  } = useSearch({ strict: false }) as {
    message?: string;
    sort?: Sort;
    only?: string;
  };
  const only = ONLY.find((o) => o === onlyParam);
  const sort: Sort = choose(sortParam, readKept("review").sort, SORTS, "fit");
  const queue = useQuery({
    queryKey: ["review"],
    queryFn: () => ok(client.GET("/api/review", { params: { query: { slim: true } } })),
    ...poll.lists,
  });
  const boxes = useQuery({
    queryKey: ["mailboxes"],
    queryFn: () => ok(client.GET("/api/mailboxes")),
  });
  const daily = useQuery({
    queryKey: ["daily", 14],
    queryFn: () => ok(client.GET("/api/reports/daily", { params: { query: { days: 14 } } })),
  });
  const reviewed: Reviewed = {
    count: daily.data?.days.at(-1)?.reviewed,
    pending: daily.isPending,
    error: daily.isError,
    retry: () => void daily.refetch(),
  };
  const [skippedIds, setSkippedIds] = useState<string[]>(readSkipped);
  const skipped = useMemo(() => new Set(skippedIds), [skippedIds]);

  // Best fit first (hot ones lead a tie); drafts skipped for now sink to the end.
  // A note sent back to be written again stays in the list as "Rewriting…" until its new draft arrives.
  // The server lists the rewrites still in flight, so a reload or another tab keeps them too.
  const [rewriting, setRewriting] = useState<ReviewItem[]>([]);
  const [stopped, setStopped] = useState<string[]>([]);
  const inFlight = useQuery({
    queryKey: ["review", "rewriting"],
    queryFn: () => ok(client.GET("/api/review/rewriting")),
    ...poll.lists,
  });
  const sentBack = useMemo(() => {
    const seen = new Set<string>();
    return [...rewriting, ...(inFlight.data ?? [])].filter((r) => {
      if (stopped.includes(r.message.id) || seen.has(r.message.id)) return false;
      seen.add(r.message.id);
      return true;
    });
  }, [rewriting, inFlight.data, stopped]);
  const waiting = useMemo(() => {
    // Kept until the queue holds a different note for the company: its new draft, or the earlier note restored.
    const here = new Map((queue.data ?? []).map((i) => [i.company.id, i.message.id]));
    return sentBack.filter((r) => here.get(r.company.id) === undefined || here.get(r.company.id) === r.message.id);
  }, [sentBack, queue.data]);
  useEffect(() => {
    // The new note (or the earlier one, restored) arrived: the selection follows it, not the list's top.
    const done = sentBack.filter((r) => !waiting.includes(r));
    if (!done.length) return;
    const gone = done.find((r) => r.message.id === message);
    const next = gone && (queue.data ?? []).find((i) => i.company.id === gone.company.id);
    if (next) pick(next.message.id);
    const ids = new Set(done.map((r) => r.message.id));
    if (rewriting.some((r) => ids.has(r.message.id))) setRewriting((all) => all.filter((r) => !ids.has(r.message.id)));
    if (inFlight.data?.some((r) => ids.has(r.message.id))) void inFlight.refetch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waiting]);
  // The two lists are polled separately: the note may leave "rewriting" before the queue shows its new draft.
  // Remember the sent-back notes, and when one the page is on is gone, follow the company's note once it is in the queue.
  const lastSent = useRef<ReviewItem[]>([]);
  useEffect(() => {
    const gone = lastSent.current.find((r) => !sentBack.some((s) => s.message.id === r.message.id) && r.message.id === message);
    if (gone) {
      const next = (queue.data ?? []).find((i) => i.company.id === gone.company.id && i.message.id !== gone.message.id);
      if (!next) return;
      pick(next.message.id);
    }
    lastSent.current = sentBack;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sentBack, queue.data]);
  const items = useMemo(
    () =>
      [...(queue.data ?? []).filter((i) => !waiting.some((r) => r.message.id === i.message.id)), ...waiting]
        .filter((i) => matchesOnly(i, only))
        .sort(
          (a, b) =>
            Number(skipped.has(a.message.id)) - Number(skipped.has(b.message.id)) ||
            (sort === "fit"
              ? (b.company.fit_score ?? -1) - (a.company.fit_score ?? -1) || Number(b.company.hot) - Number(a.company.hot)
              : ((a.message.created_at ?? "") < (b.message.created_at ?? "") ? -1 : 1) * (sort === "oldest" ? 1 : -1)),
        ),
    [queue.data, waiting, skipped, sort, only],
  );
  const setOnly = (o: string | undefined) => void navigate({ search: (p: Record<string, unknown>) => ({ ...p, only: o }), replace: true } as never);
  const index = Math.max(
    0,
    items.findIndex((i) => i.message.id === message),
  );
  const current = items[index];
  const sender = (boxes.data?.find((b) => b.is_default && b.status === "active") ?? boxes.data?.find((b) => b.status === "active"))?.address ?? null;

  const noMailbox = !!boxes.data && !boxes.data.some((b) => b.status === "active");

  const pick = useCallback(
    (id: string | undefined) =>
      void navigate({
        search: (p: Record<string, unknown>) => ({
          ...p,
          message: id,
          notafit: undefined,
        }),
        replace: true,
      } as never),
    [navigate],
  );
  const step = useCallback(
    (by: number) => {
      if (items.length) pick(items[(index + by + items.length) % items.length]!.message.id);
    },
    [items, index, pick],
  );
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || (e.target as HTMLElement).closest("input, textarea, select, [contenteditable], dialog")) return;
      if (e.key === "j") step(1);
      if (e.key === "k") step(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step]);

  const skip = () => {
    if (!current) return;
    const id = current.message.id;
    const name = current.company.name ?? current.company.domain;
    const next = items.find((i) => i.message.id !== id && !skipped.has(i.message.id)) ?? items.find((i) => i.message.id !== id);
    const after = [...skippedIds, id];
    setSkippedIds(after);
    writeSkipped(after);
    pick(next?.message.id);
    toast({
      message: `Skipped ${name} for now`,
      undo: () => {
        const back = after.filter((x) => x !== id);
        setSkippedIds(back);
        writeSkipped(back);
        pick(id);
      },
    });
  };
  const advance = () => pick((items[index + 1] ?? items[index - 1])?.message.id);

  const subtitle = queue.data
    ? items.length
      ? `${items.length} ${items.length === 1 ? words.message.toLowerCase() : words.messages.toLowerCase()} to approve. Nothing reaches your mailbox until you approve it.`
      : undefined
    : undefined;

  const panel = current && waiting.some((r) => r.message.id === current.message.id) ? (
    <RewritingNote name={current.company.name ?? current.company.domain} onCancel={() => {
        setStopped((all) => [...all, current.message.id]);
        setRewriting((all) => all.filter((r) => r.message.id !== current.message.id));
      }} />
  ) : current && (
    <DraftPanel
      key={current.message.id}
      item={current}
      sender={sender}
      mailboxes={{
        pending: boxes.isPending,
        error: boxes.isError,
        retry: () => void boxes.refetch(),
      }}
      readOnly={!workspace.role}
      compact={!wide}
      onAdvance={advance}
      onRewrite={() => setRewriting((r) => [...r, current])}
      onSkip={skip}
    />
  );

  return (
    // Wrap the whole review page (including PageHeader) as the review shortcut context.
    <div data-review-context>
      <PageHeader title={wide ? words.toApprove : `${words.toApprove}${items.length ? ` · ${index + 1} of ${items.length}` : ""}`} subtitle={wide ? subtitle : undefined} />
      {queue.isError ? (
        <ErrorState onRetry={() => void queue.refetch()} />
      ) : !queue.data ? (
        <QueueSkeleton />
      ) : items.length === 0 && only && queue.data.length ? (
        <Empty
          title={`No ${only === "flagged" ? "flagged" : "hot"} ${words.messages.toLowerCase()}`}
          action={
            <Button
              onClick={() =>
                void navigate({
                  search: (p: Record<string, unknown>) => ({
                    ...p,
                    only: undefined,
                  }),
                } as never)
              }
            >
              Show all {queue.data.length}
            </Button>
          }
        >
          The filter hides all {queue.data.length} waiting.
        </Empty>
      ) : items.length === 0 ? (
        <Empty
          title={`No ${words.messages.toLowerCase()} are waiting`}
          action={
            noMailbox ? (
              <Link to="/settings" search={{ tab: "mailboxes" } as never} className={buttonClass("secondary")}>
                Connect mailbox
              </Link>
            ) : (
              <Link to="/runs" className={buttonClass("secondary")}>
                See {words.searches.toLowerCase()}
              </Link>
            )
          }
        >
          {noMailbox
            ? "New ones appear here as the engine finishes writing them. Approved ones wait until you connect a mailbox."
            : "New ones appear here as the engine finishes writing them. Approved ones are saved as drafts in your mailbox within 15 minutes."}
        </Empty>
      ) : wide && !list.shown ? (
        <div className="grid items-start gap-4 lg:grid-cols-[3rem_minmax(0,1fr)]">
          <ListRail count={items.length}>
            <ListToggle shown={false} onToggle={list.toggle} focusRef={list.focusRef} noun={words.messages.toLowerCase()} />
          </ListRail>
          <div className="min-w-0">{panel}</div>
        </div>
      ) : wide ? (
        <MasterDetail
          list={
            <Queue
              toggle={<ListToggle shown onToggle={list.toggle} focusRef={list.focusRef} controls="review-queue" noun={words.messages.toLowerCase()} />}
              all={queue.data}
              only={only}
              onOnly={(o) =>
                void navigate({
                  search: (p: Record<string, unknown>) => ({ ...p, only: o }),
                  replace: true,
                } as never)
              }
              items={items}
              current={current?.message.id}
              skipped={skipped}
              onPick={pick}
              sort={sort}
              reviewed={reviewed}
              onSort={(next) => {
                keep("review", "sort", next === "fit" ? undefined : next);
                void navigate({
                  search: (p: Record<string, unknown>) => ({
                    ...p,
                    sort: next === "fit" ? undefined : next,
                  }),
                  replace: true,
                } as never);
              }}
            />
          }
          detail={panel}
        />
      ) : (
        <div className="flex flex-col gap-3">
          <NarrowChips all={queue.data} only={only} onOnly={setOnly} />
          <div className="flex items-center justify-between">
            <span className="flex flex-col">
              <ReviewedToday reviewed={reviewed} />
            </span>
            <span className="flex gap-1">
              <Button variant="secondary" size="sm" aria-label="Previous (K)" onClick={() => step(-1)}>
                <ChevronLeft className="size-4" />
              </Button>
              <Button variant="secondary" size="sm" aria-label="Next (J)" onClick={() => step(1)}>
                <ChevronRight className="size-4" />
              </Button>
            </span>
          </div>
          {panel}
        </div>
      )}
    </div>
  );
}
