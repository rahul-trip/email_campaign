import { isViewing, useCurrent } from "../app/session";
import { count } from "../mode/dictionary";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok, type Schemas } from "../api/client";
import { credits } from "../lib/format";
import { useEngine } from "../lib/engine";
import { useMode } from "../mode/ModeContext";
import { Block, buttonClass, Card, ErrorState, PageHeader } from "../ui/core";
import { AutoSearch } from "./finding/AutoSearch";
import { EngineCard } from "./finding/EngineCard";
import { PastSearches } from "./finding/PastSearches";
import { isLive, RunningSearch, stuckSince, useRuns } from "./finding/runs-ui";
import { totalsOf } from "./finding/runs";
import { StartSearch } from "./finding/StartSearch";
import { useCounts } from "../lib/usage";
import { poll } from "../lib/poll";

const TIMES = ["", "once", "twice", "three times", "four times", "five times", "six times"];

/**
 * Searches: the engine's automatic work first (screen 78), then the card to start a search, the one
 * that is running and the recent ones (screen 64, with 78's list), and the automatic-search switch last (a live search that stopped moving shows there as Stuck). A search
 * runs in the background, so nothing here blocks; the page only reports.
 */
export function SearchesPage() {
  const { words } = useMode();
  const { workspace } = useCurrent();
  const runs = useRuns();
  const engine = useEngine();
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), ...poll.lists });
  const active = (campaigns.data ?? []).find((c) => c.status === "active");
  const healthy = (runs.data ?? []).filter((r) => isLive(r) && !stuckSince(r));
  const live = healthy.find((r) => r.status === "running") ?? healthy.find((r) => r.status === "queued");
  const busy = (runs.data ?? []).some(isLive);
  const stopped = !engine.loading && !engine.running;
  const perDay = auto.data?.per_day;
  // The same state the cards below report: no "runs on its own" while setup holds it back.
  const often = auto.data?.reason === "setup_not_done" ? " Automatic searches start once setup is finished; you can start one now." : perDay ? ` Runs on its own ${TIMES[perDay] ?? `${perDay} times`} a day, or start one now.` : " Start one now.";

  return (
    <>
      <PageHeader
        title={words.searches}
        subtitle={`Where new ${words.records.toLowerCase()} come from.${often}`}
        actions={
          isViewing(workspace) ? undefined : (
            <a href="#start-title" className={buttonClass("primary")}>
              Start a search
            </a>
          )
        }
      />
      <div className="space-y-6">
        <EngineCard runs={runs.data} />
        {campaigns.isPending ? <Block className="h-72" /> : campaigns.isError ? <ErrorState onRetry={() => void campaigns.refetch()} /> : <StartSearch campaign={active} busy={busy} engineStopped={stopped} />}
        {live && <RunningSearch run={live} />}
        {live && <WhileItRuns run={live} />}
        {runs.data && <WeekTiles runs={runs.data} />}
        {runs.isPending ? <Block className="h-48" /> : runs.isError ? <ErrorState onRetry={() => void runs.refetch()} /> : <PastSearches runs={runs.data} busy={busy} />}
        <AutoSearch />
      </div>
    </>
  );
}

const WEEK_MS = 7 * 24 * 60 * 60 * 1000;

/** This week's searches in five numbers, read from the runs list. Shown once there is a run. */
function WeekTiles({ runs }: { runs: Schemas["RunOut"][] }) {
  const { mode } = useMode();
  const since = Date.now() - WEEK_MS;
  const week = runs.filter((r) => new Date(r.created_at).getTime() >= since);
  if (runs.length === 0) return null;
  const t = week.map((r) => totalsOf(r.counts));
  const sum = (k: "moved" | "held" | "failed" | "newLeads" | "alreadyLeads") => t.reduce((n, x) => n + x[k], 0);
  const failedRuns = week.filter((r) => r.status === "failed").length;
  const milli = week.reduce((n, r) => n + r.credits_milli, 0);
  const moved = sum("moved");
  const stuck = sum("held") + sum("failed");
  const tiles: [string, string, string][] = [
    ["Runs this week", String(week.length), failedRuns ? `${failedRuns} failed` : "none failed"],
    ["Steps completed", String(moved), ""],
    [mode === "job" ? "Companies added" : "New accounts found", String(sum("newLeads")), sum("alreadyLeads") ? `${sum("alreadyLeads")} were already yours` : ""],
    ["Held or stopped", String(stuck), stuck ? "open a search to see why" : "nothing stuck"],
    ["AI credits this week", credits(milli, false), milli && moved ? `${credits(Math.round(milli / moved), false)} per step` : "no paid calls"],
  ];
  return (
    <section aria-label="This week" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {tiles.map(([label, value, hint]) => (
        <Card key={label} className="min-w-0 p-4">
          <p className="text-small text-muted">{label}</p>
          <p className="tnum text-heading font-semibold text-ink">{value}</p>
          {hint && <p className="text-small text-ink-2">{hint}</p>}
        </Card>
      ))}
    </section>
  );
}

/** Beside a running search: what it has used so far, and what already waits for the person. */
function WhileItRuns({ run }: { run: Schemas["RunOut"] }) {
  const { words } = useMode();
  const { review } = useCounts();
  return (
    <Card className="flex flex-wrap items-center gap-x-4 gap-y-2 p-4 text-small text-ink-2">
      <span>
        AI credits so far: <span className="tnum font-semibold text-ink">{credits(run.credits_milli, false)}</span>
      </span>
      <span className="flex-1">{review > 0 ? `${count(review, words.message.toLowerCase(), words.messages.toLowerCase())} waiting for you.` : "Nothing is waiting for you yet."}</span>
      {review > 0 && (
        <Link to="/review" className={buttonClass("primary", "sm")}>
          Start reviewing
        </Link>
      )}
    </Card>
  );
}
