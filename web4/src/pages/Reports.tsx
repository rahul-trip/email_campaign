import { useQuery } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { client, ok } from "../api/client";
import { useCurrent } from "../app/session";
import { credits, percent } from "../lib/format";
import { useUsage } from "../lib/usage";
import { useMode } from "../mode/ModeContext";
import { Block, ErrorState, PageHeader } from "../ui/core";
import { Segmented } from "../ui/form";
import { DailyChart } from "./reports/charts";
import { FunnelPanel, SourcesPanel } from "./reports/Found";
import { Bar, Change, Loaded, Panel, Tile } from "./reports/parts";
import { MAX_DAYS, periodName, PERIODS, type PeriodValue } from "./reports/period";
import { FitPanel, NotAddedPanel, OutcomesPanel, WritingPanel } from "./reports/Quality";
import { VendorDetail } from "./reports/VendorDetail";

const CHART_DAYS = 14;

export function ReportsPage() {
  const { mode, words } = useMode();
  const { me, workspace } = useCurrent();
  const staff = Boolean(me.user.platform_role);
  const kind = workspace.kind;
  const navigate = useNavigate();
  const { days: asked } = useSearch({ strict: false }) as { days?: string | number };
  const period = (PERIODS.find((p) => p.value === String(asked))?.value ?? "30") as PeriodValue;
  const days = Number(period);
  const records = words.records.toLowerCase();
  const record = words.record.toLowerCase();

  // The period before is read as twice the window minus this window; the server stops at a year.
  const comparable = days * 2 <= MAX_DAYS;
  const funnelOf = (n: number) => ({ queryKey: ["funnel", n], queryFn: () => ok(client.GET("/api/reports/funnel", { params: { query: { days: n } } })) });
  const funnel = useQuery(funnelOf(days));
  const funnelBefore = useQuery({ ...funnelOf(days * 2), enabled: comparable });
  const cost = useQuery({ queryKey: ["cost", days], queryFn: () => ok(client.GET("/api/reports/cost", { params: { query: { days } } })) });
  const daily = useQuery({ queryKey: ["report-daily", CHART_DAYS], queryFn: () => ok(client.GET("/api/reports/daily", { params: { query: { days: CHART_DAYS } } })) });
  const quality = useQuery({ queryKey: ["quality"], queryFn: () => ok(client.GET("/api/reports/quality")) });
  const writing = useQuery({ queryKey: ["report-writing", days], queryFn: () => ok(client.GET("/api/reports/writing", { params: { query: { days } } })) });
  const sources = useQuery({ queryKey: ["report-sources"], queryFn: () => ok(client.GET("/api/reports/sources")) });
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const usage = useUsage();

  const f = funnel.data;
  const c = cost.data;
  const q = quality.data;
  const budget = settings.data?.budget_per_prospect_credits as number | null | undefined;
  const addedBefore = comparable && f && funnelBefore.data ? funnelBefore.data.leads - f.leads : null;
  const approvedWeek = daily.data?.days.slice(-7).reduce((sum, d) => sum + d.approved, 0);
  // An "answer" is a call that got one: paid (found or not) or taken from an earlier result.
  const reused = c?.outcomes.cache_hit ?? 0;
  const answers = c ? c.paid_calls + reused : 0;
  const plan = usage.data?.credits;
  const leadsIn = (group: string) => usage.data?.breakdown?.find((g) => g.group === group)?.leads ?? 0;
  const reached = leadsIn("reached");
  const researched = leadsIn("researched");
  const tiles = [funnel, cost, quality, daily];

  return (
    <>
      <PageHeader
        title={words.reports}
        actions={<Segmented label="Period" value={period} options={PERIODS} onChange={(v) => void navigate({ to: "/reports", search: v === "30" ? {} : { days: Number(v) }, replace: true })} />}
      />
      <div className="space-y-6">
        {tiles.some((t) => t.isError && !t.data) ? (
          <ErrorState onRetry={() => tiles.forEach((t) => void t.refetch())} />
        ) : f && c && q && approvedWeek !== undefined ? (
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
            <Tile label="Approved, last 7 days" value={approvedWeek}>
              <div className="text-muted">By you or automatically</div>
            </Tile>
            <Tile label={`New ${records}`} value={f.leads}>
              <div className="text-muted">{periodName(days)}</div>
              <Change now={f.leads} before={addedBefore} days={days} />
            </Tile>
            <Tile label="Sent without an edit" value={q.sent ? q.unedited : "–"} of={q.sent || undefined}>
              <div className="text-muted">All time{q.sent > 0 && ", approved by a person"}</div>
              <div>
                {q.unedited_share == null ? "Nothing sent yet" : `${percent(q.unedited_share)}: ${q.unedited_share >= 0.8 ? "on" : "below"} the 80% target`}
              </div>
            </Tile>
            {/* The cost report counts lead charges as well as older per-call credits, as the plan's usage does. */}
            <Tile label="Credits used" value={credits(c.total, false)}>
              <div className="text-muted">{periodName(days)}</div>
              {c.per_prospect != null && c.prospects > 0 && (
                <div>
                  {credits(c.per_prospect, false)} per {record} across {c.prospects}
                </div>
              )}
              {plan && <div>Plan month: {credits(plan.used_milli, false)}{plan.allowance != null ? ` of ${plan.allowance.toLocaleString()}` : ", no limit"}</div>}
              {(reached > 0 || researched > 0) && (
                <div>
                  {reached} {reached === 1 ? record : records} reached, {researched} only researched
                </div>
              )}
              {settings.data && <div>{budget == null ? `No budget per ${record}` : `${budget.toLocaleString()} credits per ${record}`}</div>}
              {budget != null && budget > 0 && c.per_prospect != null && c.prospects > 0 && (
                <div className="mt-1 space-y-1">
                  <Bar share={Math.min(1, c.per_prospect / 1000 / budget)} tint={c.per_prospect / 1000 > budget ? "bg-error" : "bg-primary"} />
                  <div>Average per {record}: {percent(c.per_prospect / 1000 / budget)} of the budget used</div>
                </div>
              )}
            </Tile>
          <Tile label="Answers reused" value={answers ? percent(reused / answers) : "–"} className="col-span-2 md:col-span-1">
              <div className="text-muted">{periodName(days)}</div>
              <div>{answers ? "Earlier results used again, not bought again" : "No lookups yet"}</div>
              {q.catch_all_share != null && <div>Catch-all addresses: {percent(q.catch_all_share)}</div>}
            </Tile>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
            {[0, 1, 2, 3, 4].map((i) => (
              <Block key={i} className="h-36" />
            ))}
          </div>
        )}

        <Panel title={`Last ${CHART_DAYS} days`} aside="Always the last 14 days · days in UTC">
          <Loaded query={daily} tall>
            {(d) => (d.days.some((day) => day.approved || day.leads) ? <DailyChart days={d.days} records={records} /> : <p className="text-body text-muted">Nothing added or approved in the last {CHART_DAYS} days.</p>)}
          </Loaded>
        </Panel>

        <div className="grid items-start gap-6 xl:grid-cols-2">
          <FunnelPanel query={funnel} days={days} kind={kind} />
          <SourcesPanel query={sources} />
        </div>

        <FitPanel />

        <div className="grid items-start gap-6 xl:grid-cols-2">
          <NotAddedPanel funnel={funnel} quality={quality} days={days} kind={kind} />
          <WritingPanel query={writing} days={days} />
        </div>

        {q?.outcomes && (mode === "job" || q.outcomes.contacted > 0) && <OutcomesPanel outcomes={q.outcomes} />}

        {staff && c && f && <VendorDetail cost={c} funnel={f} days={days} />}
      </div>
    </>
  );
}
