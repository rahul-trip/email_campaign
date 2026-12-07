import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../api/client";
import { useEngine } from "../lib/engine";
import { useMode } from "../mode/ModeContext";
import { Block, buttonClass, ErrorState, PageHeader } from "../ui/core";
import { AutoSearch } from "./finding/AutoSearch";
import { EngineCard } from "./finding/EngineCard";
import { PastSearches } from "./finding/PastSearches";
import { isLive, RunningSearch, stuckSince, useRuns } from "./finding/runs-ui";
import { StartSearch } from "./finding/StartSearch";

const TIMES = ["", "once", "twice", "three times", "four times", "five times", "six times"];

/**
 * Searches: the engine's automatic work first (screen 78), then the card to start a search, the one
 * that is running and the recent ones (screen 64, with 78's list), and the automatic-search switch last (a live search that stopped moving shows there as Stuck). A search
 * runs in the background, so nothing here blocks; the page only reports.
 */
export function SearchesPage() {
  const { words } = useMode();
  const runs = useRuns();
  const engine = useEngine();
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), refetchInterval: 30_000 });
  const active = (campaigns.data ?? []).find((c) => c.status === "active");
  const healthy = (runs.data ?? []).filter((r) => isLive(r) && !stuckSince(r));
  const live = healthy.find((r) => r.status === "running") ?? healthy.find((r) => r.status === "queued");
  const busy = (runs.data ?? []).some(isLive);
  const stopped = !engine.loading && !engine.running;
  const perDay = auto.data?.per_day;
  const often = perDay ? ` Runs on its own ${TIMES[perDay] ?? `${perDay} times`} a day, or start one now.` : " Start one now.";

  return (
    <>
      <PageHeader
        title={words.searches}
        subtitle={`Where new ${words.records.toLowerCase()} come from.${often}`}
        actions={
          <a href="#start-title" className={buttonClass("secondary")}>
            Start a search
          </a>
        }
      />
      <div className="space-y-6">
        <EngineCard runs={runs.data} />
        {campaigns.isPending ? <Block className="h-72" /> : campaigns.isError ? <ErrorState onRetry={() => void campaigns.refetch()} /> : <StartSearch campaign={active} busy={busy} engineStopped={stopped} />}
        {live && <RunningSearch run={live} />}
        {runs.isPending ? <Block className="h-48" /> : runs.isError ? <ErrorState onRetry={() => void runs.refetch()} /> : <PastSearches runs={runs.data} busy={busy} />}
        <AutoSearch />
      </div>
    </>
  );
}
