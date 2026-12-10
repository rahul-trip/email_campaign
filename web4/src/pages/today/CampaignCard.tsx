/**
 * The campaign (a job seeker's search) the engine works for: its name, what it asks for, and how
 * the scores spread against the minimum.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../../api/client";
import { isViewing, useCurrent } from "../../app/session";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Block, ErrorState } from "../../ui/core";
import { Histogram } from "./Histogram";
import { LINK, Panel } from "./parts";
import { campaignName } from "../../lib/format";

const list = (value: unknown): string[] =>
  Array.isArray(value)
    ? value.filter((v): v is string => typeof v === "string" && v.trim() !== "")
    : [];

/** "Remote or Berlin · Seed to Series C", from the job seeker's own choices only. */
function preferences(brief: Record<string, unknown>): string {
  const places = [
    ...(brief.remote === true ? ["Remote"] : []),
    ...list(brief.regions),
  ];
  const stages = list(brief.funding_stages);
  return [
    places.join(" or "),
    stages.length > 1 ? `${stages[0]} to ${stages.at(-1)}` : stages[0],
  ]
    .filter(Boolean)
    .join(" · ");
}

export function CampaignCard() {
  const { mode, words } = useMode();
  const { workspace } = useCurrent();
  const job = mode === "job";
  const records = words.records.toLowerCase();
  const campaigns = useQuery({
    queryKey: ["campaigns"],
    queryFn: () => ok(client.GET("/api/settings/campaigns")),
  });
  // The same keys as Reports, so both pages share one read.
  const fit = useQuery({
    queryKey: ["report-fit"],
    queryFn: () => ok(client.GET("/api/reports/fit")),
  });
  const campaign = fit.data?.campaign_id;
  const minimum = fit.data?.min_fit_score ?? null;
  // The bands are ten wide, so "below the minimum" is scored minus those at or above it.
  const atOrAbove = useQuery({
    queryKey: ["report-fit-above", campaign, minimum],
    enabled: Boolean(campaign) && minimum !== null,
    queryFn: () =>
      ok(
        client.GET("/api/companies", {
          params: {
            query: { campaign_id: campaign, min_fit: minimum, limit: 1 },
          },
        }),
      ).then((r) => r.total),
  });
  const active = campaigns.data?.find((c) => c.status === "active");
  const brief = (active?.icp_brief ?? {}) as Record<string, unknown>;
  const ruleOuts = list(brief.disqualifiers).length;
  const below =
    fit.data && atOrAbove.data !== undefined
      ? Math.max(0, fit.data.scored - atOrAbove.data)
      : null;
  const line = job
    ? preferences(brief)
    : active
      ? `Minimum score ${active.min_fit_score} · ${ruleOuts} ${ruleOuts === 1 ? "rule-out" : "rule-outs"}`
      : "";
  const pill =
    active &&
    (job ? (
      <span className="inline-flex min-h-6 shrink-0 items-center rounded-full border border-line px-2.5 text-label font-semibold text-ink-2">
        Active
      </span>
    ) : (
      <StatusBadge kind="pass" label="Active" />
    ));
  const criteria =
    !job
      ? words.criteria
      : words.criteria.toLowerCase();
  const verb = isViewing(workspace) ? "See" : job ? "Edit" : "Open";
  return (
    <Panel
      id="campaign"
      title={job ? "Your search" : campaignName(active?.name, "Campaign")}
      aside={!job && pill}
    >
      {campaigns.isError && !campaigns.data ? (
        <ErrorState onRetry={() => void campaigns.refetch()} />
      ) : !campaigns.data ? (
        <div role="status" aria-label="Loading" className="space-y-3">
          <Block className="h-5 w-3/4" />
          <Block className="h-36" />
        </div>
      ) : !active ? (
        <p className="text-body text-muted">
          {job ? "No job search is active." : "No campaign is active."}
        </p>
      ) : (
        <>
          {job && (
            <div className="flex items-start justify-between gap-3">
              <p className="min-w-0 text-body font-semibold break-words text-ink">
                {campaignName(active.name)}
              </p>
              {pill}
            </div>
          )}
          {line && (
            <p className="mt-1 text-small break-words text-muted">{line}</p>
          )}
          <div className="mt-3">
            {fit.isError && !fit.data ? (
              <ErrorState
                title="We couldn't load the scores"
                onRetry={() => void fit.refetch()}
              />
            ) : !fit.data ? (
              <Block className="h-36" />
            ) : fit.data.scored === 0 ? (
              <p className="tnum text-small text-muted">0 scored so far</p>
            ) : (
              <>
                <Histogram
                  bands={fit.data.bands}
                  minimum={minimum}
                  records={records}
                />
                <p className="tnum mt-2 text-small text-muted">
                  {fit.data.scored} scored
                  {below !== null && ` · ${below} below your minimum`}
                </p>
              </>
            )}
          </div>
        </>
      )}
      <div className="mt-3 border-t border-line pt-3">
        <Link to="/campaigns" className={LINK}>
          {verb} {job ? criteria : "campaign"}
        </Link>
      </div>
    </Panel>
  );
}
