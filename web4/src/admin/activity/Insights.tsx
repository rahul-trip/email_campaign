/**
 * The Insights half of the staff Activity page: KPIs, trend, when people use it, feature adoption,
 * retention, time to first value, web vs chat apps, the most engaged people, customers going quiet
 * and where people came from. Figures: GET /api/admin/activity/insights. Loaded lazily (recharts).
 */
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { cx } from "../../lib/cx";
import { DICTIONARY } from "../../mode/dictionary";
import { Empty, ErrorState } from "../../ui/core";
import { Segmented } from "../../ui/form";
import { LinesChart, StackedChart } from "../analytics/charts";
import { ChartCard } from "../analytics/ui";
import { A } from "../nav";
import { Block } from "../../ui/core";
import { Pill } from "../kit";
import { Bar, CohortTable, Heatmap } from "./charts";
import { dateText, duration, useUrl, zoneName } from "./helpers";

type Insights = Schemas["ActivityInsightsOut"];
type Kpis = Schemas["InsightKpisOut"];

const DAYS = [
  { value: "7", label: "7 days" },
  { value: "30", label: "30 days" },
  { value: "90", label: "90 days" },
] as const;
const KINDS = [
  { value: "", label: "All" },
  { value: "seller", label: DICTIONARY.customer.name },
  { value: "job_seeker", label: DICTIONARY.job.name },
] as const;

/** The change since the previous period, in words, coloured by whether it is good news. */
function Change({ text, tone }: { text: string; tone: "good" | "bad" | "same" }) {
  return <span className={cx(tone === "good" && "text-success", tone === "bad" && "text-attention")}>{text}</span>;
}
function change(now: number, then: number, opts: { unit?: string; relative?: boolean; upIsGood?: boolean } = {}) {
  const { unit = "", relative = false, upIsGood = true } = opts;
  if (now === then) return <Change text="Same as before" tone="same" />;
  const up = now > then;
  const size = relative && then ? `${Math.round((Math.abs(now - then) / then) * 100)}%` : `${Math.abs(now - then)}${unit}`;
  return <Change text={`${up ? "+" : "-"}${size} on the previous period`} tone={up === upIsGood ? "good" : "bad"} />;
}

function Tile({ label, value, hint }: { label: string; value: ReactNode; hint: ReactNode }) {
  return (
    <div className="card p-4">
      <div className="text-small text-muted">{label}</div>
      <div className="tnum mt-1 text-title font-semibold text-ink">{value}</div>
      <div className="mt-0.5 text-small text-muted">{hint}</div>
    </div>
  );
}

function Tiles({ now, before }: { now: Kpis; before: Kpis }) {
  const t = now.median_seconds_to_first_approval;
  const p = before.median_seconds_to_first_approval;
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
      <Tile label="Active people" value={now.active_people.toLocaleString()} hint={change(now.active_people, before.active_people, { relative: true })} />
      <Tile label="New sign-ups" value={now.new_signups.toLocaleString()} hint={change(now.new_signups, before.new_signups)} />
      <Tile label="Stickiness DAU/WAU" value={`${now.stickiness_pct}%`} hint={change(now.stickiness_pct, before.stickiness_pct, { unit: " pts" })} />
      <Tile
        label="Time to first approval"
        value={duration(t)}
        hint={t != null && p != null ? (t === p ? "Same as before" : <Change text={`${t < p ? "-" : "+"}${duration(Math.abs(t - p))} on the previous period`} tone={t < p ? "good" : "bad"} />) : "Median, sign-up to first approved draft"}
      />
      <Tile label="Customers going quiet" value={now.quiet_customers.toLocaleString()} hint={<>14+ days quiet · {change(now.quiet_customers, before.quiet_customers, { upIsGood: false })}</>} />
    </div>
  );
}

const Quiet = ({ children }: { children: ReactNode }) => <p className="py-6 text-center text-small text-muted">{children}</p>;

function Cards({ d, days }: { d: Insights; days: number }) {
  const zone = zoneName();
  const trend = d.trend.map((r) => ({ day: r.day, daily: r.daily, weekly: r.weekly }));
  const channels = d.channels.map((r) => ({ day: r.day, web: r.web, chat: r.chat_apps }));
  const steps = d.time_to_value.steps;
  const dropAt = d.time_to_value.biggest_drop;
  const dropIndex = steps.findIndex((s) => s.step === dropAt);
  const dropText = dropIndex > 0 ? `${steps[dropIndex - 1]!.label} → ${steps[dropIndex]!.label}` : null;
  const top = Math.max(1, ...d.sources.map((s) => s.signups));
  const arrow = (a: { pct: number; previous_pct: number }) => (a.pct > a.previous_pct ? { glyph: "↑", word: "up", cls: "text-success" } : a.pct < a.previous_pct ? { glyph: "↓", word: "down", cls: "text-attention" } : { glyph: "→", word: "flat", cls: "text-muted" });
  const any = (xs: number[]) => xs.some((x) => x > 0);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-2">
      <ChartCard className="lg:col-span-2" title="Engagement trend" aside="People per day and per week">
        {any(trend.map((r) => r.daily)) ? (
          <LinesChart data={trend} series={[{ key: "daily", label: "Daily active people", color: "var(--chart-1)" }, { key: "weekly", label: "Weekly active people", color: "var(--chart-2)" }]} label={`Daily and weekly active people over ${days} days`} whole />
        ) : <Quiet>No activity in this period.</Quiet>}
      </ChartCard>

      <ChartCard title="When people use it" aside={`Your local time (${zone})`}>
        {any(d.heatmap.flat()) ? <Heatmap grid={d.heatmap} /> : <Quiet>No activity in this period.</Quiet>}
      </ChartCard>

      <ChartCard title="Feature adoption" aside="% of active people, against the previous period">
        {d.adoption.length === 0 ? <Quiet>No features used in this period.</Quiet> : (
          <ul className="space-y-2.5" aria-label="Feature adoption">
            {d.adoption.map((a) => {
              const ar = arrow(a);
              return (
                <li key={a.feature} className="flex items-center gap-3 text-body">
                  <span className="w-40 shrink-0 truncate text-ink-2 max-sm:w-32">{a.label}</span>
                  <Bar share={a.pct / 100} />
                  <span className="tnum w-10 shrink-0 text-right font-medium text-ink">{a.pct}%</span>
                  <span className={cx("w-5 shrink-0 text-center font-semibold", ar.cls)} title={`${ar.word} from ${a.previous_pct}%`} aria-label={`${ar.word} from ${a.previous_pct}%`}>{ar.glyph}</span>
                </li>
              );
            })}
          </ul>
        )}
      </ChartCard>

      <ChartCard className="lg:col-span-2" title="Retention" aside="Weekly sign-up cohorts: share still active each week">
        {d.retention.length === 0 ? <Quiet>No sign-up cohorts yet.</Quiet> : (
          <CohortTable label="Weekly sign-up cohorts" rows={d.retention.map((r) => ({ week: dateText(r.week_start), users: r.users, weeks: r.weeks }))} />
        )}
      </ChartCard>

      <ChartCard title="Time to first value" aside={dropText ? <Pill tone="attention">{`Biggest drop-off: ${dropText}`}</Pill> : undefined}>
        {steps.length === 0 || steps[0]!.reached === 0 ? <Quiet>No sign-ups in this period.</Quiet> : (
          <ol className="space-y-3">
            {steps.map((s, i) => (
              <li key={s.step}>
                <div className="mb-1 flex justify-between gap-2 text-small">
                  <span className={cx("text-ink-2", i === dropIndex && "font-semibold text-ink")}>{s.label}</span>
                  <span className="tnum text-ink">
                    {i > 0 && <span className="text-muted">{duration(s.median_seconds)} · </span>}
                    <span className="font-semibold">{s.pct}%</span>
                  </span>
                </div>
                <Bar share={s.pct / 100} />
              </li>
            ))}
          </ol>
        )}
      </ChartCard>

      <ChartCard title="Web vs chat apps" aside="People per day">
        {any(channels.flatMap((r) => [r.web, r.chat])) ? (
          <StackedChart data={channels} series={[{ key: "web", label: "Web app", color: "var(--chart-1)" }, { key: "chat", label: "Chat app", color: "var(--chart-2)" }]} label={`People per day using the web app and chat apps over ${days} days`} whole />
        ) : <Quiet>No activity in this period.</Quiet>}
      </ChartCard>

      <ChartCard title="Most engaged people" aside={`Last ${days} days`}>
        {d.engaged.length === 0 ? <Quiet>No one was active in this period.</Quiet> : (
          <ul className="divide-y divide-line">
            {d.engaged.map((p) => (
              <li key={p.user_id} className="flex flex-wrap items-baseline justify-between gap-x-3 py-2 text-body">
                <span className="min-w-0">
                  <span className="font-medium text-ink">{p.name || p.email}</span>
                  {p.workspace_name && <span className="text-muted"> · {p.workspace_name}</span>}
                </span>
                <span className="text-small text-muted">{p.active_days} {p.active_days === 1 ? "day" : "days"}{p.top_feature_label ? ` · ${p.top_feature_label}` : ""}</span>
              </li>
            ))}
          </ul>
        )}
      </ChartCard>

      <ChartCard title="Customers going quiet" aside="No activity recently">
        {d.going_quiet.length === 0 ? <Quiet>No customers have gone quiet.</Quiet> : (
          <ul className="divide-y divide-line">
            {d.going_quiet.map((c) => (
              <li key={c.workspace_id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-body">
                <span className="min-w-0">
                  <A to="/customers/$id" params={{ id: c.workspace_id }} className="font-medium text-ink hover:underline">{c.name}</A>
                  <span className="block text-small text-muted">Last active {dateText(c.last_active_at)}</span>
                </span>
                <Pill tone={c.days_quiet >= 14 ? "error" : "muted"}>{c.days_quiet} days</Pill>
              </li>
            ))}
          </ul>
        )}
      </ChartCard>

      <ChartCard className="lg:col-span-2" title="Where people came from" aside={`Sign-ups in the last ${days} days`}>
        {d.sources.length === 0 ? <Quiet>No sign-ups in this period.</Quiet> : (
          <ul className="space-y-2.5" aria-label="Sign-ups by source">
            {d.sources.map((s) => {
              const name = [s.source, s.medium, s.campaign].filter(Boolean).join(" / ");
              return (
                <li key={name} className="flex items-center gap-3 text-body">
                  <span className="w-48 shrink-0 truncate text-ink-2 max-sm:w-32" title={name}>{name}</span>
                  <Bar share={s.signups / top} />
                  <span className="tnum w-28 shrink-0 text-right text-small text-ink max-sm:w-20"><span className="font-semibold">{s.signups}</span> <span className="text-muted">· {s.activated} active</span></span>
                </li>
              );
            })}
          </ul>
        )}
      </ChartCard>
    </div>
  );
}

export default function InsightsSection() {
  const [get, patch] = useUrl();
  const days = get("idays", "30");
  const kind = get("ikind");
  const tz = zoneName();
  const query = { days: Number(days), kind: (kind || undefined) as Schemas["WorkspaceKind"] | undefined, tz };
  const insights = useQuery({ queryKey: ["admin", "activity-insights", query], queryFn: () => ok(client.GET("/api/admin/activity/insights", { params: { query } })) });
  return (
    <section aria-labelledby="insights-h" className="mb-8">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <h2 id="insights-h" className="text-heading font-semibold text-ink">Insights</h2>
        <div className="flex flex-wrap items-center gap-3">
          <Segmented label="Insights period" value={days as (typeof DAYS)[number]["value"]} onChange={(v) => patch({ idays: v === "30" ? "" : v })} options={DAYS} />
          <Segmented label="Workspace kind" value={kind as (typeof KINDS)[number]["value"]} onChange={(v) => patch({ ikind: v })} options={KINDS} />
        </div>
      </div>
      {insights.isError ? (
        <ErrorState onRetry={() => void insights.refetch()} />
      ) : !insights.data ? (
        <div role="status" aria-label="Loading the insights" className="grid gap-4 lg:grid-cols-2"><Block className="h-28 lg:col-span-2" /><Block className="h-64" /><Block className="h-64" /></div>
      ) : insights.data.kpis.active_people === 0 && insights.data.kpis.new_signups === 0 && insights.data.heatmap.flat().every((v) => v === 0) ? (
        <Empty title="No activity in this period">Try a longer period or both kinds of workspace.</Empty>
      ) : (
        <div className="space-y-4" aria-busy={insights.isFetching}>
          <Tiles now={insights.data.kpis} before={insights.data.previous} />
          <Cards d={insights.data} days={Number(days)} />
        </div>
      )}
    </section>
  );
}
