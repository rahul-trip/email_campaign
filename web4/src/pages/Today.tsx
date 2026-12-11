import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../api/client";
import { useCounts } from "../lib/usage";
import { useMode } from "../mode/ModeContext";
import { Stepper } from "../ui/Stepper";
import { Block, buttonClass, Empty, ErrorState, PageHeader } from "../ui/core";
import { useMailboxState } from "../lib/mailboxState";
import { isViewing, useCurrent } from "../app/session";
import { Activity } from "./today/Activity";
import { CampaignCard } from "./today/CampaignCard";
import { ChatAppsNudge } from "./today/ChatApps";
import { FirstDay, firstDaySubtitle, isFirstDay } from "./today/FirstDay";
import { foundFit, isLive, useRuns } from "./finding/runs-ui";
import { Notice } from "../ui/Notice";
import { LinkedInReady } from "./today/LinkedInReady";
import { NeedsYouCard } from "./today/NeedsYouCard";
import { NumberCard, NumberStrip } from "./today/Numbers";
import { Panel } from "./today/parts";
import { PlansDue } from "./today/PlansDue";
import { TopCard } from "./today/TopCard";
import { Welcome } from "./today/Welcome";
import { inSentence } from "./finding/common";
import { poll } from "../lib/poll";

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
  const { status, review } = useCounts();
  const top = useQuery({
    queryKey: ["review", "top3"],
    queryFn: () =>
      ok(
        client.GET("/api/review", {
          params: { query: { limit: 3, best: true, slim: true } },
        }),
      ),
    ...poll.lists,
  });

  const runs = useRuns();
  const firstDay =
    !!top.data &&
    isFirstDay(status.data?.by_status, review, top.data.length);

  // Past the first day the greeting already says what waits: the heading stays for screen readers only.
  const subtitle = firstDay ? firstDaySubtitle(runs.data?.find(isLive), job) : undefined;

  const sections = (
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-4">
        <Activity />
        {job && <PlansDue />}
        <LinkedInReady />
      </div>
      <div className="min-w-0 space-y-4">
        {!job && <PlansDue />}
        <CampaignCard />
        {job && !firstDay && <NumberCard />}
        <NeedsYouCard />
        {!firstDay && <Pipeline />}
        {/* The quiet foot of the side column: a suggestion never outranks the day's work. */}
        <ChatAppsNudge />
      </div>
    </div>
  );

  if (firstDay)
    return (
      <>
        <MailboxLine />
        <Welcome>
          <PageHeader title={words.home} subtitle={subtitle} />
        </Welcome>
        <FirstDay>{sections}</FirstDay>
      </>
    );

  return (
    <>
      <Welcome>
        <h1 className="sr-only">{words.home}</h1>
      </Welcome>

      {!job && <NumberStrip />}
      <MailboxLine />
      <SearchWaiting />
      <NoFits />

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
  const { review } = useCounts();
  if (!buckets) return null;
  const total = Object.values(buckets).reduce((n, v) => n + v, 0);
  if (!total) return null;
  const links: [string, string, number][] = [
    ["Waiting for you", "review", review],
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
            <Link {...(tab === "review" ? { to: "/review" } : { to: "/leads", search: { tab } as never })} className="flex min-h-11 items-center justify-between gap-2 rounded-control bg-surface-2 px-3 hover:bg-surface-3">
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
 * A slim card when automatic searching is held back (as GET /api/runs/auto-discovery reports it): what holds
 * it and the one place to fix that. Nothing when it runs normally, is between searches, or was switched off.
 */
function SearchWaiting() {
  const { words } = useMode();
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), ...poll.lists });
  const d = auto.data;
  if (!d?.reason) return null;
  type Held = { text: string; to: string; label: string; search?: Record<string, string> };
  const searches = `See ${words.searches.toLowerCase()}`;
  const why: Partial<Record<NonNullable<typeof d.reason>, Held>> = {
    engine_stopped: { text: "Automatic searching is waiting: the engine is stopped.", to: "/runs", label: searches },
    idle: { text: "Automatic searching is paused: nobody used the workspace for 6 days. It resumes on its own.", to: "/runs", label: searches },
    no_campaign: { text: `Automatic searching is waiting for an active ${inSentence(words.criteria)}.`, to: "/campaigns", label: `Open ${inSentence(words.criteria)}` },
    setup_not_done: { text: "Automatic searching starts once setup is finished.", to: "/onboarding", label: "Finish setup" },
    no_credits: { text: "Automatic searching is paused: no credits are left this month.", to: "/settings", search: { tab: "plan" }, label: "See your plan" },
    review_full: { text: `Automatic searching is paused: ${d.waiting_for_review} ${words.messages.toLowerCase()} wait for you. It resumes below ${d.review_limit}.`, to: "/review", label: `Approve ${words.messages.toLowerCase()}` },
    backlog: { text: `Automatic searching is waiting while the ${words.records.toLowerCase()} already found are worked on.`, to: "/runs", label: searches },
  };
  const held = why[d.reason];
  if (!held) return null;
  return (
    <div data-testid="search-waiting" className="mb-6 flex flex-wrap items-center gap-3 rounded-card bg-attention-soft px-4 py-3">
      <span aria-hidden className="size-2 shrink-0 rounded-full bg-attention-dot" />
      <p className="min-w-0 flex-1 text-body font-semibold text-ink">{held.text}</p>
      <Link to={held.to} search={held.search as never} className={buttonClass("secondary", "sm")}>
        {held.label}
      </Link>
    </div>
  );
}

/** The newest finished search found no fit: say so, and offer the two ways on. */
function NoFits() {
  const { words } = useMode();
  const runs = useRuns();
  const last = [...(runs.data ?? [])].sort((x, y) => (y.created_at ?? "").localeCompare(x.created_at ?? ""))[0];
  if (!last || isLive(last) || last.status === "failed" || last.status === "cancelled") return null;
  const found = foundFit(last);
  if (!found || found.fit > 0) return null;
  return (
    <div className="mb-6">
      <Notice
        tone="info"
        title="The last search found no fits"
        action={
          <div className="flex flex-wrap gap-2">
            <Link to="/campaigns" className={buttonClass("secondary", "sm")}>
              Widen {inSentence(words.criteria)}
            </Link>
            <Link to="/targets" className={buttonClass("secondary", "sm")}>
              Add {words.records.toLowerCase()} yourself
            </Link>
          </div>
        }
      >
        {found.found === 0 ? "It looked but nothing came back." : `It found ${found.found}, and none passed the fit check.`}
      </Notice>
    </div>
  );
}

/** A slim attention card while no mailbox works. Nothing blocks and nothing is sent. */
function MailboxLine() {
  const { mode } = useMode();
  const what = mode === "job" ? "approved notes" : "approved emails";
  const readOnly = isViewing(useCurrent().workspace);
  const state = useMailboxState();
  if (!state || state === "ok") return null;
  const none = state === "none";
  return (
    <div data-testid="mailbox-card" className="mb-6 flex flex-wrap items-center gap-3 rounded-card bg-attention-soft px-4 py-3">
      <span aria-hidden className="mailbox-dot size-2 shrink-0 rounded-full bg-attention-dot" />
      <p className="min-w-0 flex-1 text-body font-semibold text-ink">
        {none ? `Connect your mailbox so ${what} can be saved as drafts` : `Reconnect your mailbox so ${what} can be saved as drafts`}
      </p>
      {!readOnly && (
        <Link to="/settings" search={{ tab: "mailboxes" } as never} className={buttonClass("primary", "sm")}>
          {none ? "Connect mailbox" : "Reconnect mailbox"}
        </Link>
      )}
    </div>
  );
}
