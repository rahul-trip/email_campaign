import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../api/client";
import { useCounts } from "../lib/usage";
import { count } from "../mode/dictionary";
import { useMode } from "../mode/ModeContext";
import { Stepper } from "../ui/Stepper";
import { Block, buttonClass, Empty, ErrorState, PageHeader } from "../ui/core";
import { Activity } from "./today/Activity";
import { CampaignCard } from "./today/CampaignCard";
import { FirstDay, firstDaySubtitle, isFirstDay } from "./today/FirstDay";
import { isLive, useRuns } from "./finding/runs-ui";
import { LinkedInReady } from "./today/LinkedInReady";
import { NeedsYouCard } from "./today/NeedsYouCard";
import { NumberCard, NumberStrip } from "./today/Numbers";
import { Panel } from "./today/parts";
import { PlansDue } from "./today/PlansDue";
import { TopCard } from "./today/TopCard";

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
  const { status, review, needsYou } = useCounts();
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
    : status.data
    ? `${count(review, words.message.toLowerCase(), words.messages.toLowerCase())} ready ${job ? "to approve" : "for approval"} · ${count(needsYou, words.record.toLowerCase(), words.records.toLowerCase())} ${needsYou === 1 ? "needs" : "need"} you`
    : undefined;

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
      </div>
    </div>
  );

  if (firstDay)
    return (
      <>
        <PageHeader title="Today" subtitle={subtitle} />
        <FirstDay>{sections}</FirstDay>
      </>
    );

  return (
    <>
      <PageHeader title="Today" subtitle={subtitle} />

      {!job && <NumberStrip />}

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
        <Stepper byStatus={status.data.by_status} attention="review" />
      ) : status.isError ? (
        <ErrorState onRetry={() => void status.refetch()} />
      ) : (
        <Block className="h-48" />
      )}
    </Panel>
  );
}
