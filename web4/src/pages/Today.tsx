import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../api/client";
import { useCounts } from "../lib/usage";
import { count } from "../mode/dictionary";
import { useMode } from "../mode/ModeContext";
import { Stepper } from "../ui/Stepper";
import { Block, buttonClass, Empty, ErrorState, PageHeader } from "../ui/core";
import { useMailboxState } from "../lib/mailboxState";
import { isViewing, useCurrent } from "../app/session";
import { Activity } from "./today/Activity";
import { Desk } from "./today/desk/Desk";
import { CampaignCard } from "./today/CampaignCard";
import { ChatAppsNudge } from "./today/ChatApps";
import { FirstDay, firstDaySubtitle, isFirstDay } from "./today/FirstDay";
import { isLive, useRuns } from "./finding/runs-ui";
import { LinkedInReady } from "./today/LinkedInReady";
import { NeedsYouCard } from "./today/NeedsYouCard";
import { NumberCard, NumberStrip } from "./today/Numbers";
import { Panel } from "./today/parts";
import { PlansDue } from "./today/PlansDue";
import { TopCard } from "./today/TopCard";
import { Welcome } from "./today/Welcome";
import { inSentence } from "./finding/common";

/**
 * Today opens on what needs a person (the best few drafts to approve), never an empty search bar.
 * Each section reads and fails on its own, so none holds the cards back. Both modes share the
 * sections; the words and the arrangement change (screens 86 and 87). Before anything has reached
 * a person (no card to approve, nothing past review) it shows the first-day layout instead of the
 * cards and figures: the live pipeline, what is set up, and what to do meanwhile (screens 69, 6a).
 */
export function Today() {
  const { words, mode } = useMode();
  const job = mode === "job";
  const { status, review, needsYou, ready } = useCounts();
  const top = useQuery({
    queryKey: ["review", "top3"],
    queryFn: () =>
      ok(
        client.GET("/api/review", {
          params: { query: { limit: 3, best: true, slim: true } },
        }),
      ),
    refetchInterval: 30_000,
  });

  const runs = useRuns();
  const firstDay =
    !!top.data &&
    isFirstDay(status.data?.by_status, review, top.data.length);

  const subtitle = firstDay
    ? firstDaySubtitle(runs.data?.find(isLive), job)
    : ready
    ? `${count(review, words.message.toLowerCase(), words.messages.toLowerCase())} ready ${job ? "to approve" : "for approval"} · ${count(needsYou, words.record.toLowerCase(), words.records.toLowerCase())} ${needsYou === 1 ? "needs" : "need"} you`
    : undefined;

  const sections = (
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-4">
        <Activity />
        {job && <PlansDue />}
        <LinkedInReady />
        <ChatAppsNudge />
      </div>
      <div className="min-w-0 space-y-4">
        {!job && <PlansDue />}
        <CampaignCard />
        {job && !firstDay && <NumberCard />}
        <NeedsYouCard />
        {!firstDay && <Pipeline />}
      </div>
    </div>
  );

  if (firstDay)
    return (
      <>
        {job && <MailboxLine />}
        <Welcome>
          <PageHeader title={words.home} subtitle={subtitle} />
        </Welcome>
        <FirstDay>{sections}</FirstDay>
      </>
    );

  // Job Search: the desk (a letter, what waits, what was done); Customer Search keeps the cards and figures below.
  if (job)
    return (
      <>
        <h1 className="sr-only">{words.home}</h1>
        <MailboxLine />
        <SearchWaiting />
        <Desk items={top.data} error={top.isError} retry={() => void top.refetch()} />
      </>
    );

  return (
    <>
      <Welcome>
        <PageHeader title={words.home} subtitle={subtitle} />
      </Welcome>

      {!job && <NumberStrip />}
      {job && <MailboxLine />}
      <SearchWaiting />

      <section
        aria-label={`${words.messages} ready to approve`}
        className="mb-6"
      >
        {top.isError && !top.data ? (
          <ErrorState onRetry={() => void top.refetch()} />
        ) : !top.data ? (
          <div className="grid gap-4 lg:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <Block key={i} className="h-48" />
            ))}
          </div>
        ) : top.data.length === 0 ? (
          <Empty
            title={`No ${words.messages.toLowerCase()} are waiting`}
            action={
              <Link to="/runs" className={buttonClass("secondary")}>
                See {words.searches.toLowerCase()}
              </Link>
            }
          >
            The engine writes them as it finishes researching. When one is ready
            it appears here first.
          </Empty>
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {top.data.map((item, i) => (
              <TopCard key={item.company.id} item={item} primary={i === 0} />
            ))}
          </div>
        )}
      </section>

      {sections}
    </>
  );
}

/** Where each record is now, by stage. */
function Pipeline() {
  const { status } = useCounts();
  return (
    <Panel id="pipeline" title="Where each one is now">
      {status.data ? (
        <>
          <Stepper byStatus={status.data.by_status} attention="review" />
          <Buckets buckets={status.data.buckets} />
        </>
      ) : status.isError ? (
        <ErrorState onRetry={() => void status.refetch()} />
      ) : (
        <Block className="h-48" />
      )}
    </Panel>
  );
}

/** How many were looked at, and where they went: each number opens that part of the list. */
function Buckets({ buckets }: { buckets?: Record<string, number> }) {
  if (!buckets) return null;
  const total = Object.values(buckets).reduce((n, v) => n + v, 0);
  if (!total) return null;
  const links: [string, string, number][] = [
    ["Reached you", "done", buckets.done ?? 0],
    ["Being worked on", "working", buckets.working ?? 0],
    ["Needs a decision", "held", buckets.decision ?? 0],
    ["Screened out", "stopped", buckets.screened_out ?? 0],
  ];
  return (
    <div className="mt-4 border-t border-line pt-3 text-small text-ink-2">
      <p>{total} looked at. Most are meant to drop out: screening keeps your list sharp.</p>
      <ul className="mt-2 grid grid-cols-2 gap-2">
        {links.map(([label, tab, n]) => (
          <li key={tab}>
            <Link to="/leads" search={{ tab } as never} className="flex min-h-11 items-center justify-between gap-2 rounded-control bg-surface-2 px-3 hover:bg-surface-3">
              <span className="min-w-0 truncate">{label}</span>
              <span className="tnum font-semibold text-ink">{n}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * One line when automatic searching is held back (as GET /api/runs/auto-discovery reports it);
 * nothing when it runs normally, is between searches, or was switched off on purpose.
 */
function SearchWaiting() {
  const { words } = useMode();
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), refetchInterval: 60_000 });
  const d = auto.data;
  if (!d?.reason) return null;
  const why: Partial<Record<NonNullable<typeof d.reason>, string>> = {
    engine_stopped: "Automatic searching is waiting: the engine is stopped.",
    no_campaign: `Automatic searching is waiting for an active ${inSentence(words.criteria)}.`,
    setup_not_done: "Automatic searching starts once setup is finished.",
    no_credits: "Automatic searching is paused: no credits are left this month.",
    review_full: `Automatic searching is paused: ${d.waiting_for_review} ${words.messages.toLowerCase()} wait for you. It resumes below ${d.review_limit}.`,
    backlog: `Automatic searching is waiting while the ${words.records.toLowerCase()} already found are worked on.`,
  };
  const text = why[d.reason];
  if (!text) return null;
  return (
    <p className="mb-6 text-small text-ink-2">
      {text}{" "}
      <Link to="/runs" className="font-semibold text-primary hover:underline">
        See {words.searches.toLowerCase()}
      </Link>
    </p>
  );
}

/** Job Search: a slim attention card while no mailbox works. Nothing blocks and nothing is sent. */
function MailboxLine() {
  const readOnly = isViewing(useCurrent().workspace);
  const state = useMailboxState();
  if (!state || state === "ok") return null;
  const none = state === "none";
  return (
    <div data-testid="mailbox-card" className="mb-6 flex flex-wrap items-center gap-3 rounded-card bg-attention-soft px-4 py-3">
      <span aria-hidden className="mailbox-dot size-2 shrink-0 rounded-full bg-attention-dot" />
      <p className="min-w-0 flex-1 text-body font-semibold text-ink">
        {none ? "Connect your mailbox so approved notes can be saved as drafts" : "Reconnect your mailbox so approved notes can be saved as drafts"}
      </p>
      {!readOnly && (
        <Link to="/settings" search={{ tab: "mailboxes" } as never} className={buttonClass("primary", "sm")}>
          {none ? "Connect mailbox" : "Reconnect mailbox"}
        </Link>
      )}
    </div>
  );
}
