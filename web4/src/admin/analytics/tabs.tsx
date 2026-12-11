/**
 * The four tabs of staff Analytics: vendors, email finding (the waterfall), discovery sources and
 * AI models. Each reads one staff route, draws its charts and hands its visible table to the page
 * for "Export CSV". Staff only (ADR 0057): customers never reach these routes.
 */
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { cx } from "../../lib/cx";
import { credits, usd } from "../../lib/format";
import { Empty } from "../../ui/core";
import { Gate, SortTh, Table, Td, Th, useSort } from "../kit";
import { BarsChart, LinesChart, Spark, StackedChart, ZoomBar, colorAt, type Series } from "./charts";
import { ChartCard, Figure, dayList, groupBy, int, pct, rate, seconds, type CsvTable } from "./ui";

export type Filters = { days: number; workspace: string; kind: string };
export type TabProps = Filters & {
  setCsv: (csv: CsvTable | null) => void;
  onLoaded: (when: number) => void;
};

const THRESHOLD = 0.05;
const query = (f: Filters) => ({
  days: f.days,
  ...(f.workspace && { workspace_id: f.workspace }),
  ...(f.kind && { kind: f.kind as "seller" | "job_seeker" }),
});
/** A vendor's display name, as the Vendors page words it ("Anymail Finder"), from the admin vendors list. */
function useNames(): (code: string) => string {
  const q = useQuery({ queryKey: ["admin", "vendors"], queryFn: () => ok(client.GET("/api/admin/vendors")), staleTime: 60_000 });
  const names = new Map((q.data?.vendors ?? []).map((v) => [v.code, v.name]));
  return (code) => names.get(code) ?? words(code);
}
const words = (key: string) => key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());

/** Loads one route and reports when it arrived; shows a skeleton, the error, or "No calls in this period". */
function Loaded<T extends { series: unknown[] }>({
  q,
  empty,
  onLoaded,
  children,
}: {
  q: ReturnType<typeof useQuery<T>>;
  empty: string;
  onLoaded: (when: number) => void;
  children: (data: T) => ReactNode;
}) {
  useEffect(() => {
    if (q.dataUpdatedAt) onLoaded(q.dataUpdatedAt);
  }, [q.dataUpdatedAt, onLoaded]);
  return (
    <Gate query={q} rows={6}>
      {(data) => (data.series.length === 0 ? <Empty title={empty}>Try a longer period, or all workspaces.</Empty> : <>{children(data)}</>)}
    </Gate>
  );
}

function useCsv(setCsv: TabProps["setCsv"], csv: CsvTable | null) {
  const text = JSON.stringify(csv);
  useEffect(() => {
    setCsv(csv);
    return () => setCsv(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);
}

const Tiles = ({ children }: { children: ReactNode }) => <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">{children}</div>;
const Pair = ({ children }: { children: ReactNode }) => <div className="mb-4 grid gap-4 lg:grid-cols-2">{children}</div>;
/** One name picked in a bar chart or the table: the table shows only it. */
function useChoice(): [string | null, (name: string) => void, () => void] {
  const [sel, set] = useState<string | null>(null);
  return [sel, (name) => set((now) => (now === name ? null : name)), () => set(null)];
}

function FilterChip({ value, clear }: { value: string | null; clear: () => void }) {
  if (!value) return null;
  return (
    <button
      type="button"
      onClick={clear}
      aria-label={`Clear the filter on ${value}`}
      className="mb-2 inline-flex min-h-8 items-center gap-1.5 rounded-full border border-primary-line bg-primary-soft px-3 text-small font-semibold text-primary-on-soft"
    >
      Showing only {value}
      <X className="size-3.5" aria-hidden />
    </button>
  );
}

/** A name in a table that picks it, as clicking its bar does. */
function Pick({ name, sel, pick, children }: { name: string; sel: string | null; pick: (name: string) => void; children?: ReactNode }) {
  return (
    <button type="button" aria-pressed={sel === name} onClick={() => pick(name)} title="Show only this one" className="-mx-1 min-h-8 rounded px-1 text-left font-semibold hover:underline">
      {children ?? name}
    </button>
  );
}

const num = "tnum text-right";

// ------------------------------------------------------------------ vendors

export function VendorsTab(f: TabProps) {
  const q = useQuery({
    queryKey: ["admin", "analytics", "vendors", f.days, f.workspace, f.kind],
    queryFn: () =>
      ok(
        client.GET("/api/admin/analytics/vendors", {
          params: { query: query(f) },
        }),
      ),
  });
  return (
    <Loaded q={q} empty="No calls in this period" onLoaded={f.onLoaded}>
      {(data) => <VendorsBody data={data} setCsv={f.setCsv} />}
    </Loaded>
  );
}

type VendorRow = {
  provider: string;
  operation: string;
  calls: number;
  hits: number;
  misses: number;
  cache_hits: number;
  errors: number;
  blocked: number;
  cost: number;
  p50: number | null;
  p95: number | null;
};

function VendorsBody({ data, setCsv }: { data: Schemas["AnalyticsVendorsOut"]; setCsv: TabProps["setCsv"] }) {
  const nm = useNames();
  const days = dayList(data.since, data.days);
  const providers = [...new Set(data.totals.map((t) => t.provider))].sort((a, b) => cost(data, b) - cost(data, a));
  const series: Series[] = providers.map((p, i) => ({
    key: p,
    label: nm(p),
    color: colorAt(i),
  }));
  const by = groupBy(data.series, (r) => r.day);
  const perDay = days.map((day) => {
    const rows = by.get(day) ?? [];
    const calls = rows.reduce((a, r) => a + r.calls, 0);
    const errors = rows.reduce((a, r) => a + r.errors, 0);
    const weighted = (pick: (r: (typeof rows)[number]) => number | null | undefined) => {
      const live = rows.filter((r) => pick(r) != null && r.calls > 0);
      const n = live.reduce((a, r) => a + r.calls, 0);
      return n ? live.reduce((a, r) => a + (pick(r) ?? 0) * r.calls, 0) / n : null;
    };
    const point: Record<string, string | number | null> = {
      day,
      errorRate: calls ? errors / calls : null,
      p50: weighted((r) => r.p50_ms),
      p95: rows.reduce<number | null>((m, r) => (r.p95_ms == null ? m : Math.max(m ?? 0, r.p95_ms)), null),
    };
    for (const p of providers) point[p] = rows.filter((r) => r.provider === p).reduce((a, r) => a + r.calls, 0);
    return point;
  });
  const total = data.totals.reduce(
    (a, t) => ({
      calls: a.calls + t.calls,
      errors: a.errors + t.errors,
      cost: a.cost + t.cost_micro_usd,
    }),
    { calls: 0, errors: 0, cost: 0 },
  );
  const live = data.totals.filter((t) => t.calls > 0);
  const median = weightedMean(live.map((t) => [t.p50_ms, t.calls]));
  const slow = Math.max(0, ...live.map((t) => t.p95_ms ?? 0));
  const errRate = rate(total.errors, total.calls);

  const rows: VendorRow[] = data.totals.map((t) => ({
    provider: t.provider,
    operation: t.operation,
    calls: t.calls,
    hits: t.hits,
    misses: t.misses,
    cache_hits: t.cache_hits,
    errors: t.errors,
    blocked: t.blocked,
    cost: t.cost_micro_usd,
    p50: t.p50_ms ?? null,
    p95: t.p95_ms ?? null,
  }));
  const sort = useSort<VendorRow>(
    {
      vendor: (r) => r.provider,
      operation: (r) => r.operation,
      calls: (r) => r.calls,
      hits: (r) => r.hits,
      misses: (r) => r.misses,
      reused: (r) => r.cache_hits,
      errors: (r) => r.errors,
      blocked: (r) => r.blocked,
      cost: (r) => r.cost,
      p50: (r) => r.p50,
      p95: (r) => r.p95,
    },
    { key: "cost", dir: "descending" },
  );
  const [sel, pick, clear] = useChoice();
  const shown = sort.apply(sel ? rows.filter((r) => nm(r.provider) === sel) : rows);
  useCsv(setCsv, {
    name: "vendor-operations",
    headers: ["Vendor", "Operation", "Calls", "Hits", "Misses", "Reused answers", "Errors", "Blocked by cap", "Cost USD", "p50 ms", "p95 ms"],
    rows: shown.map((r) => [nm(r.provider), r.operation, r.calls, r.hits, r.misses, r.cache_hits, r.errors, r.blocked, (r.cost / 1e6).toFixed(4), r.p50, r.p95]),
  });
  const trend = (r: VendorRow) => days.map((d) => (by.get(d) ?? []).filter((x) => x.provider === r.provider && x.operation === r.operation).reduce((a, x) => a + x.calls, 0));

  return (
    <>
      <ZoomBar />
      <Tiles>
        <Figure label="Calls" value={int(total.calls)} hint={`Across ${providers.length} active ${providers.length === 1 ? "vendor" : "vendors"}`} />
        <Figure label="Error rate" value={pct(errRate)} tone={errRate > THRESHOLD ? "error" : undefined} hint={`Threshold: ${pct(THRESHOLD)}`} />
        <Figure label="Cost" value={usd(total.cost)} hint={`${usd(total.calls ? total.cost / total.calls : 0)} avg per call`} />
        <Figure label="p95 latency" value={seconds(slow)} hint={`Median: ${seconds(median)}`} />
      </Tiles>
      <Pair>
        <ChartCard title="Calls per day" aside={`Last ${data.days} days`}>
          <StackedChart data={perDay} series={series} label="Calls per day, stacked by vendor" />
        </ChartCard>
        <ChartCard title="Error rate per day" aside={`Threshold: ${pct(THRESHOLD, 0)}`}>
          <LinesChart
            data={perDay}
            series={[
              {
                key: "errorRate",
                label: "Error rate",
                color: "var(--chart-1)",
              },
            ]}
            fmt={(n) => pct(n, 1)}
            threshold={THRESHOLD}
            thresholdLabel="5%"
            yMax={Math.max(0.06, ...perDay.map((p) => Number(p.errorRate ?? 0)))}
            label="Error rate per day"
            legend={false}
          />
        </ChartCard>
      </Pair>
      <Pair>
        <ChartCard title="Cost by vendor" aside={`Total: ${usd(total.cost)}`}>
          <BarsChart
            rows={providers.map((p, i) => ({
              name: nm(p),
              value: cost(data, p),
              color: colorAt(i),
            }))}
            fmt={usd}
            label="Cost by vendor"
            selected={sel}
            onSelect={pick}
          />
        </ChartCard>
        <ChartCard title="Latency p50 and p95" aside="Median and slowest 5%">
          <LinesChart
            data={perDay}
            series={[
              { key: "p50", label: "p50", color: "var(--chart-2)" },
              { key: "p95", label: "p95", color: "var(--chart-1)" },
            ]}
            fmt={(n) => seconds(n)}
            label="Median and slowest-5% response time per day"
          />
        </ChartCard>
      </Pair>
      <h3 className="mb-2 text-heading font-semibold text-ink">Vendor operations</h3>
      <FilterChip value={sel} clear={clear} />
      <Table>
        <thead>
          <tr>
            <SortTh label="Vendor" id="vendor" s={sort} />
            <SortTh label="Operation" id="operation" s={sort} />
            <SortTh label="Calls" id="calls" s={sort} className="text-right" />
            <SortTh label="Hits" id="hits" s={sort} className="text-right" />
            <SortTh label="Misses" id="misses" s={sort} className="text-right" />
            <SortTh label="Reused answers" id="reused" s={sort} className="text-right" />
            <SortTh label="Errors" id="errors" s={sort} className="text-right" />
            <SortTh label="Blocked by cap" id="blocked" s={sort} className="text-right" />
            <SortTh label="Cost" id="cost" s={sort} className="text-right" />
            <SortTh label="p50" id="p50" s={sort} className="text-right" />
            <SortTh label="p95" id="p95" s={sort} className="text-right" />
            <Th className="text-right">Trend</Th>
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={`${r.provider}/${r.operation}`}>
              <Td label="Vendor">
                <Pick name={nm(r.provider)} sel={sel} pick={pick} />
              </Td>
              <Td label="Operation" className="text-muted">
                {words(r.operation)}
              </Td>
              <Td label="Calls" className={num}>
                {int(r.calls)}
              </Td>
              <Td label="Hits" className={num}>
                {int(r.hits)}
              </Td>
              <Td label="Misses" className={num}>
                {int(r.misses)}
              </Td>
              <Td label="Reused answers" className={num}>
                {int(r.cache_hits)}
              </Td>
              <Td label="Errors" className={cx(num, r.errors > 0 && "text-error")}>
                {int(r.errors)}
              </Td>
              <Td label="Blocked by cap" className={num}>
                {int(r.blocked)}
              </Td>
              <Td label="Cost" className={cx(num, "font-semibold")}>
                {usd(r.cost)}
              </Td>
              <Td label="p50" className={num}>
                {seconds(r.p50)}
              </Td>
              <Td label="p95" className={num}>
                {seconds(r.p95)}
              </Td>
              <Td label="Trend" className="text-right">
                <Spark values={trend(r)} labels={days} color={colorAt(providers.indexOf(r.provider))} label={`${nm(r.provider)} ${words(r.operation)} calls per day`} />
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );
}

const cost = (data: Schemas["AnalyticsVendorsOut"], provider: string) => data.totals.filter((t) => t.provider === provider).reduce((a, t) => a + t.cost_micro_usd, 0);
function weightedMean(pairs: [number | null | undefined, number][]): number | null {
  const live = pairs.filter((p): p is [number, number] => p[0] != null && p[1] > 0);
  const n = live.reduce((a, p) => a + p[1], 0);
  return n ? live.reduce((a, p) => a + p[0] * p[1], 0) / n : null;
}

// ------------------------------------------------------------------ email finding

export function WaterfallTab(f: TabProps) {
  const q = useQuery({
    queryKey: ["admin", "analytics", "waterfall", f.days, f.workspace, f.kind],
    queryFn: () =>
      ok(
        client.GET("/api/admin/analytics/waterfall", {
          params: { query: query(f) },
        }),
      ),
  });
  return (
    <Loaded q={q} empty="No verified addresses in this period" onLoaded={f.onLoaded}>
      {(data) => <WaterfallBody data={data} setCsv={f.setCsv} />}
    </Loaded>
  );
}

function WaterfallBody({ data, setCsv }: { data: Schemas["AnalyticsWaterfallOut"]; setCsv: TabProps["setCsv"] }) {
  const nm = useNames();
  const days = dayList(data.since, data.days);
  const by = new Map(data.series.map((r) => [r.day, r]));
  const finders = Object.keys(data.found_by).sort((a, b) => (data.found_by[b] ?? 0) - (data.found_by[a] ?? 0));
  const series: Series[] = finders.map((k, i) => ({
    key: k,
    label: nm(k),
    color: colorAt(i),
  }));
  const found = Object.values(data.found_by).reduce((a, n) => a + n, 0);
  const directory = data.found_by.directory ?? 0;
  const perDay = days.map((day) => {
    const r = by.get(day);
    const point: Record<string, string | number | null> = {
      day,
      directory: r?.directory_hit_share ?? null,
      catchAll: r?.catch_all_share ?? null,
      perVerified: r?.cost_per_verified_micro_usd ?? null,
    };
    for (const k of finders) point[k] = r?.found_by[k] ?? 0;
    return point;
  });
  const shares = data.series.map((r) => r.catch_all_share).filter((n): n is number => n != null);
  const catchAll = shares.length ? shares.reduce((a, n) => a + n, 0) / shares.length : null;
  const [sel, pick, clear] = useChoice();
  const outcomes = Object.entries(data.verifier_outcomes).sort((a, b) => b[1] - a[1]);
  useCsv(setCsv, {
    name: "email-finding",
    headers: ["Finder", "Addresses found", "Share"],
    rows: finders.map((k) => [nm(k), data.found_by[k] ?? 0, found ? ((data.found_by[k] ?? 0) / found).toFixed(4) : 0]),
  });
  return (
    <>
      <ZoomBar />
      <Tiles>
        <Figure label="Verified addresses" value={int(data.verified)} hint={`${int(found)} found by a finder`} />
        <Figure label="Directory hit share" value={pct(found ? directory / found : null)} hint="Found in our own directory" />
        <Figure label="Catch-all share" value={pct(catchAll)} hint="Domains that accept any address" />
        <Figure label="Cost per verified address" value={data.cost_per_verified_micro_usd == null ? "–" : usd(data.cost_per_verified_micro_usd)} hint={`${usd(data.cost_micro_usd)} in total`} />
      </Tiles>
      <Pair>
        <ChartCard title="Addresses found per day" aside="By finder">
          <StackedChart kind="bar" data={perDay} series={series} label="Addresses found per day, stacked by finder" />
        </ChartCard>
        <ChartCard title="Where verified addresses came from" aside={`${int(found)} found`}>
          <BarsChart
            rows={finders.map((k, i) => ({
              name: nm(k),
              value: data.found_by[k] ?? 0,
              color: colorAt(i),
            }))}
            label="Addresses found, by finder"
            selected={sel}
            onSelect={pick}
          />
        </ChartCard>
      </Pair>
      <Pair>
        <ChartCard title="Directory and catch-all share per day">
          <LinesChart
            data={perDay}
            series={[
              {
                key: "directory",
                label: "Directory hits",
                color: "var(--chart-1)",
              },
              { key: "catchAll", label: "Catch-all", color: "var(--chart-4)" },
            ]}
            fmt={(n) => pct(n, 0)}
            yMax={1}
            label="Directory hit share and catch-all share per day"
          />
        </ChartCard>
        <ChartCard title="Verifier outcomes">
          <BarsChart
            rows={outcomes.map(([k, v], i) => ({
              name: nm(k),
              value: v,
              color: colorAt(i),
            }))}
            label="Verifier outcomes"
          />
        </ChartCard>
      </Pair>
      <Pair>
        <ChartCard title="Cost per verified address, per day">
          <LinesChart
            data={perDay}
            series={[
              {
                key: "perVerified",
                label: "Cost per verified address",
                color: "var(--chart-3)",
              },
            ]}
            fmt={(n) => usd(n)}
            label="Cost per verified address per day"
            legend={false}
          />
        </ChartCard>
        <div>
          <h3 className="mb-2 text-heading font-semibold text-ink">Finders</h3>
          <FilterChip value={sel} clear={clear} />
          <Table>
            <thead>
              <tr>
                <Th>Finder</Th>
                <Th className="text-right">Found</Th>
                <Th className="text-right">Share</Th>
              </tr>
            </thead>
            <tbody>
              {finders
                .filter((k) => !sel || nm(k) === sel)
                .map((k) => (
                  <tr key={k}>
                    <Td label="Finder">
                      <Pick name={nm(k)} sel={sel} pick={pick} />
                    </Td>
                    <Td label="Found" className={num}>
                      {int(data.found_by[k])}
                    </Td>
                    <Td label="Share" className={num}>
                      {pct(found ? (data.found_by[k] ?? 0) / found : null)}
                    </Td>
                  </tr>
                ))}
            </tbody>
          </Table>
        </div>
      </Pair>
    </>
  );
}

// ------------------------------------------------------------------ discovery sources

export function SourcesTab(f: TabProps) {
  const q = useQuery({
    queryKey: ["admin", "analytics", "sources", f.days, f.workspace, f.kind],
    queryFn: () =>
      ok(
        client.GET("/api/admin/analytics/sources", {
          params: { query: query(f) },
        }),
      ),
  });
  return (
    <Loaded q={q} empty="No discovery in this period" onLoaded={f.onLoaded}>
      {(data) => <SourcesBody data={data} setCsv={f.setCsv} />}
    </Loaded>
  );
}

function SourcesBody({ data, setCsv }: { data: Schemas["AnalyticsSourcesOut"]; setCsv: TabProps["setCsv"] }) {
  const days = dayList(data.since, data.days);
  const by = groupBy(data.series, (r) => r.day);
  const names = data.totals.map((t) => t.source);
  const series: Series[] = names.map((k, i) => ({
    key: k,
    label: words(k),
    color: colorAt(i),
  }));
  const perDay = days.map((day) => {
    const point: Record<string, string | number | null> = { day };
    for (const k of names) point[k] = (by.get(day) ?? []).filter((r) => r.source === k).reduce((a, r) => a + r.leads, 0);
    return point;
  });
  const sum = (pick: (t: (typeof data.totals)[number]) => number) => data.totals.reduce((a, t) => a + pick(t), 0);
  const named = sum((t) => t.named);
  const leads = sum((t) => t.leads);
  const passed = sum((t) => t.passed_gate);
  const sort = useSort<(typeof data.totals)[number]>(
    {
      source: (t) => t.source,
      named: (t) => t.named,
      leads: (t) => t.leads,
      passed: (t) => t.passed_gate,
      rate: (t) => t.rate,
    },
    { key: "passed", dir: "descending" },
  );
  const [sel, pick, clear] = useChoice();
  const shown = sort.apply(sel ? data.totals.filter((t) => words(t.source) === sel) : data.totals);
  useCsv(setCsv, {
    name: "discovery-sources",
    headers: ["Source", "Named", "Leads", "Passed the gate", "Rate"],
    rows: shown.map((t) => [words(t.source), t.named, t.leads, t.passed_gate, t.rate.toFixed(4)]),
  });
  const verdicts = Object.entries(data.verdicts).sort((a, b) => b[1] - a[1]);
  return (
    <>
      <ZoomBar />
      <Tiles>
        <Figure label="Companies named" value={int(named)} hint={`Across ${names.length} ${names.length === 1 ? "source" : "sources"}`} />
        <Figure label="Became leads" value={int(leads)} hint={`${pct(rate(leads, named), 0)} of those named`} />
        <Figure label="Passed the fit gate" value={int(passed)} hint={`${pct(rate(passed, leads), 0)} of leads`} />
        <Figure label="Pass rate" value={pct(rate(passed, named))} hint="Passed, of all named" />
      </Tiles>
      <Pair>
        <ChartCard title="Leads per day" aside="By source">
          <StackedChart kind="bar" data={perDay} series={series} label="Leads per day, stacked by source" />
        </ChartCard>
        <ChartCard title="Funnel" aside="Named to passed the gate">
          <BarsChart
            rows={data.funnel.map((s) => ({
              name: words(s.step),
              value: s.count,
            }))}
            color="var(--chart-1)"
            label="Discovery funnel"
          />
        </ChartCard>
      </Pair>
      <Pair>
        <ChartCard title="Sources by passed the gate" aside="Click a bar to filter the table">
          <BarsChart
            rows={[...data.totals]
              .sort((a, b) => b.passed_gate - a.passed_gate)
              .map((t) => ({
                name: words(t.source),
                value: t.passed_gate,
                color: colorAt(names.indexOf(t.source)),
              }))}
            label="Passed the gate, by source"
            selected={sel}
            onSelect={pick}
          />
        </ChartCard>
        <ChartCard title="Screening verdicts">
          <BarsChart
            rows={verdicts.map(([k, v], i) => ({
              name: words(k),
              value: v,
              color: colorAt(i),
            }))}
            label="Screening verdicts"
          />
        </ChartCard>
        <div>
          <h3 className="mb-2 text-heading font-semibold text-ink">Sources</h3>
          <FilterChip value={sel} clear={clear} />
          <Table>
            <thead>
              <tr>
                <SortTh label="Source" id="source" s={sort} />
                <SortTh label="Named" id="named" s={sort} className="text-right" />
                <SortTh label="Leads" id="leads" s={sort} className="text-right" />
                <SortTh label="Passed the gate" id="passed" s={sort} className="text-right" />
                <SortTh label="Rate" id="rate" s={sort} className="text-right" />
              </tr>
            </thead>
            <tbody>
              {shown.map((t) => (
                <tr key={t.source}>
                  <Td label="Source">
                    <Pick name={words(t.source)} sel={sel} pick={pick} />
                  </Td>
                  <Td label="Named" className={num}>
                    {int(t.named)}
                  </Td>
                  <Td label="Leads" className={num}>
                    {int(t.leads)}
                  </Td>
                  <Td label="Passed the gate" className={num}>
                    {int(t.passed_gate)}
                  </Td>
                  <Td label="Rate" className={num}>
                    {pct(t.rate, 0)}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      </Pair>
    </>
  );
}

// ------------------------------------------------------------------ AI models

export function ModelsTab(f: TabProps) {
  const q = useQuery({
    queryKey: ["admin", "analytics", "models", f.days, f.workspace, f.kind],
    queryFn: () =>
      ok(
        client.GET("/api/admin/analytics/models", {
          params: { query: query(f) },
        }),
      ),
  });
  return (
    <Loaded q={q} empty="No calls in this period" onLoaded={f.onLoaded}>
      {(data) => <ModelsBody data={data} setCsv={f.setCsv} />}
    </Loaded>
  );
}

function ModelsBody({ data, setCsv }: { data: Schemas["AnalyticsModelsOut"]; setCsv: TabProps["setCsv"] }) {
  const days = dayList(data.since, data.days);
  const by = groupBy(data.series, (r) => r.day);
  const models = [...data.totals].sort((a, b) => b.cost_micro_usd - a.cost_micro_usd).map((t) => t.model);
  const series: Series[] = models.map((k, i) => ({
    key: k,
    label: k,
    color: colorAt(i),
  }));
  const perDay = days.map((day) => {
    const point: Record<string, string | number | null> = { day };
    for (const k of models) point[k] = (by.get(day) ?? []).filter((r) => r.model === k).reduce((a, r) => a + r.calls, 0);
    return point;
  });
  const latency = days.map((day) => {
    const rows = (by.get(day) ?? []).filter((r) => r.calls > 0);
    return {
      day,
      p50: weightedMean(rows.map((r) => [r.p50_ms, r.calls])),
      p95: rows.reduce<number | null>((m, r) => (r.p95_ms == null ? m : Math.max(m ?? 0, r.p95_ms)), null),
    };
  });
  const total = data.totals.reduce(
    (a, t) => ({
      calls: a.calls + t.calls,
      errors: a.errors + t.errors,
      tin: a.tin + t.tokens_in,
      tout: a.tout + t.tokens_out,
      cost: a.cost + t.cost_micro_usd,
    }),
    { calls: 0, errors: 0, tin: 0, tout: 0, cost: 0 },
  );
  const sort = useSort<(typeof data.totals)[number]>(
    {
      model: (t) => t.model,
      calls: (t) => t.calls,
      tin: (t) => t.tokens_in,
      tout: (t) => t.tokens_out,
      cost: (t) => t.cost_micro_usd,
      errors: (t) => t.errors,
      p50: (t) => t.p50_ms,
      p95: (t) => t.p95_ms,
    },
    { key: "cost", dir: "descending" },
  );
  const [sel, pick, clear] = useChoice();
  const shown = sort.apply(sel ? data.totals.filter((t) => t.model === sel) : data.totals);
  useCsv(setCsv, {
    name: "ai-models",
    headers: ["Model", "Provider", "Calls", "Tokens in", "Tokens out", "Cost USD", "Errors", "Blocked by cap", "Reused answers", "p50 ms", "p95 ms"],
    rows: shown.map((t) => [t.model, t.provider ?? "", t.calls, t.tokens_in, t.tokens_out, (t.cost_micro_usd / 1e6).toFixed(4), t.errors, t.blocked, t.cache_hits, t.p50_ms ?? null, t.p95_ms ?? null]),
  });
  return (
    <>
      <ZoomBar />
      <Tiles>
        <Figure label="Calls" value={int(total.calls)} hint={`Across ${models.length} ${models.length === 1 ? "model" : "models"}`} />
        <Figure label="Tokens" value={int(total.tin + total.tout)} hint={`${int(total.tin)} in · ${int(total.tout)} out`} />
        <Figure label="Cost" value={usd(total.cost)} hint={`${usd(total.calls ? total.cost / total.calls : 0)} avg per call`} />
        <Figure label="Error rate" value={pct(rate(total.errors, total.calls))} tone={rate(total.errors, total.calls) > THRESHOLD ? "error" : undefined} hint={`Threshold: ${pct(THRESHOLD)}`} />
      </Tiles>
      <Pair>
        <ChartCard title="Calls per day" aside="By model">
          <StackedChart data={perDay} series={series} label="Calls per day, stacked by model" />
        </ChartCard>
        <ChartCard title="Cost by model" aside={`Total: ${usd(total.cost)}`}>
          <BarsChart
            rows={models.map((m, i) => ({
              name: m,
              value: data.totals.find((t) => t.model === m)?.cost_micro_usd ?? 0,
              color: colorAt(i),
            }))}
            fmt={usd}
            label="Cost by model"
            selected={sel}
            onSelect={pick}
          />
        </ChartCard>
      </Pair>
      <Pair>
        <ChartCard title="Latency p50 and p95" aside="Median and slowest 5%">
          <LinesChart
            data={latency}
            series={[
              { key: "p50", label: "p50", color: "var(--chart-2)" },
              { key: "p95", label: "p95", color: "var(--chart-1)" },
            ]}
            fmt={(n) => seconds(n)}
            label="Model latency per day"
          />
        </ChartCard>
        <ChartCard title="Tokens by model">
          <BarsChart
            rows={models.map((m, i) => {
              const t = data.totals.find((x) => x.model === m);
              return {
                name: m,
                value: (t?.tokens_in ?? 0) + (t?.tokens_out ?? 0),
                color: colorAt(i),
              };
            })}
            label="Tokens by model"
            selected={sel}
            onSelect={pick}
          />
        </ChartCard>
      </Pair>
      <h3 className="mb-2 text-heading font-semibold text-ink">Models</h3>
      <FilterChip value={sel} clear={clear} />
      <Table>
        <thead>
          <tr>
            <SortTh label="Model" id="model" s={sort} />
            <Th>Provider</Th>
            <SortTh label="Calls" id="calls" s={sort} className="text-right" />
            <SortTh label="Tokens in" id="tin" s={sort} className="text-right" />
            <SortTh label="Tokens out" id="tout" s={sort} className="text-right" />
            <SortTh label="Cost" id="cost" s={sort} className="text-right" />
            <SortTh label="Errors" id="errors" s={sort} className="text-right" />
            <SortTh label="p50" id="p50" s={sort} className="text-right" />
            <SortTh label="p95" id="p95" s={sort} className="text-right" />
          </tr>
        </thead>
        <tbody>
          {shown.map((t) => (
            <tr key={t.model}>
              <Td label="Model">
                <Pick name={t.model} sel={sel} pick={pick} />
              </Td>
              <Td label="Provider">{t.provider || "—"}</Td>
              <Td label="Calls" className={num}>
                {int(t.calls)}
              </Td>
              <Td label="Tokens in" className={num}>
                {int(t.tokens_in)}
              </Td>
              <Td label="Tokens out" className={num}>
                {int(t.tokens_out)}
              </Td>
              <Td label="Cost" className={cx(num, "font-semibold")}>
                {usd(t.cost_micro_usd)}
              </Td>
              <Td label="Errors" className={cx(num, t.errors > 0 && "text-error")}>
                {int(t.errors)}
              </Td>
              <Td label="p50" className={num}>
                {seconds(t.p50_ms)}
              </Td>
              <Td label="p95" className={num}>
                {seconds(t.p95_ms)}
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );
}

// ------------------------------------------------------------------ costs

export function CostsTab(f: TabProps) {
  const q = useQuery({
    queryKey: ["admin", "analytics", "costs", f.days, f.workspace, f.kind],
    queryFn: () => ok(client.GET("/api/admin/analytics/costs", { params: { query: query(f) } })),
  });
  useEffect(() => {
    if (q.dataUpdatedAt) f.onLoaded(q.dataUpdatedAt);
  }, [q.dataUpdatedAt, f]);
  return <Gate query={q} rows={6}>{(data) => <CostsBody data={data} setCsv={f.setCsv} />}</Gate>;
}

const perLead = (micro: number | null | undefined) => (micro == null ? "–" : usd(micro));

function CostsBody({ data, setCsv }: { data: Schemas["AnalyticsCostsOut"]; setCsv: TabProps["setCsv"] }) {
  const names = useNames();
  const sort = useSort<(typeof data.workspaces)[number]>(
    {
      name: (w) => w.name,
      researched: (w) => w.researched,
      reached: (w) => w.reached,
      credits: (w) => w.credits_milli,
      model: (w) => w.model_micro_usd,
      vendor: (w) => w.vendor_micro_usd,
      total: (w) => w.total_micro_usd,
      perLead: (w) => w.per_lead_micro_usd,
    },
    { key: "total", dir: "descending" },
  );
  const rows = sort.apply(data.workspaces);
  useCsv(setCsv, {
    name: "costs",
    headers: ["Workspace", "Leads researched", "Leads reached", "AI credits charged", "Model USD", "Vendor USD", "Total USD", "USD per researched lead"],
    rows: rows.map((w) => [w.name, w.researched, w.reached, (w.credits_milli / 1000).toFixed(3), (w.model_micro_usd / 1e6).toFixed(4), (w.vendor_micro_usd / 1e6).toFixed(4), (w.total_micro_usd / 1e6).toFixed(4), w.per_lead_micro_usd == null ? null : (w.per_lead_micro_usd / 1e6).toFixed(4)]),
  });
  const unpriced = data.unpriced_model_calls;
  return (
    <>
      <Tiles>
        <Figure label="Total cost" value={usd(data.total_micro_usd)} hint={`${usd(data.model_micro_usd)} models · ${usd(data.vendor_micro_usd)} vendors`} />
        <Figure label="Per researched lead" value={perLead(data.per_researched_micro_usd)} hint={`${int(data.leads_researched)} leads researched`} />
        <Figure label="Per reached lead" value={perLead(data.per_reached_micro_usd)} hint={`${int(data.leads_reached)} leads reached`} />
        <Figure label="Outside leads" value={usd(data.outside_leads_micro_usd)} hint="Discovery, setup and briefs" />
      </Tiles>
      <Tiles>
        <Figure label="Credits charged" value={credits(data.credits_milli, false)} hint="Charged to customers for leads" />
        <Figure label="Worth at list value" value={usd(data.list_value_micro_usd)} hint={`Against ${usd(data.total_micro_usd)} of cost`} />
        <Figure label="Margin at list value" value={usd(data.list_value_micro_usd - data.total_micro_usd)} tone={data.list_value_micro_usd < data.total_micro_usd ? "error" : undefined} hint="Credits at list value minus cost" />
        <Figure label="Model calls with no price" value={int(unpriced)} tone={unpriced > 0 ? "error" : undefined} hint={unpriced > 0 ? `${int(data.unpriced_model_tokens)} tokens, counted as $0` : "Every paid model call is priced"} />
      </Tiles>
      <p className="mb-4 text-small text-muted">Nobody pays money yet, so credits are valued at the credit&apos;s list value ({usd(data.credit_value_micro_usd)} each).{unpriced > 0 && " Model calls with no price recorded are not free: their cost is missing from the totals."}</p>
      <h3 className="mb-2 text-heading font-semibold text-ink">Workspaces</h3>
      {rows.length === 0 ? (
        <Empty title="No cost in this period">Try a longer period, or all workspaces.</Empty>
      ) : (
        <Table>
          <thead>
            <tr>
              <SortTh label="Workspace" id="name" s={sort} />
              <SortTh label="Researched" id="researched" s={sort} className="text-right" />
              <SortTh label="Reached" id="reached" s={sort} className="text-right" />
              <SortTh label="Credits charged" id="credits" s={sort} className="text-right" />
              <SortTh label="Models" id="model" s={sort} className="text-right" />
              <SortTh label="Vendors" id="vendor" s={sort} className="text-right" />
              <SortTh label="Total" id="total" s={sort} className="text-right" />
              <SortTh label="Per lead" id="perLead" s={sort} className="text-right" />
            </tr>
          </thead>
          <tbody>
            {rows.map((w) => (
              <tr key={w.workspace_id}>
                <Td label="Workspace">{w.name || w.workspace_id}</Td>
                <Td label="Researched" className={num}>{int(w.researched)}</Td>
                <Td label="Reached" className={num}>{int(w.reached)}</Td>
                <Td label="Credits charged" className={num}>{credits(w.credits_milli, false)}</Td>
                <Td label="Models" className={num}>{usd(w.model_micro_usd)}</Td>
                <Td label="Vendors" className={num}>{usd(w.vendor_micro_usd)}</Td>
                <Td label="Total" className={num}>{usd(w.total_micro_usd)}</Td>
                <Td label="Per lead" className={num}>{perLead(w.per_lead_micro_usd)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      <h3 className="mb-2 mt-6 text-heading font-semibold text-ink">Providers</h3>
      <Table>
        <thead>
          <tr>
            <Th>Provider</Th>
            <Th className="text-right">Paid calls</Th>
            <Th className="text-right">Reused answers</Th>
            <Th className="text-right">Cost</Th>
          </tr>
        </thead>
        <tbody>
          {data.providers.map((p) => (
            <tr key={p.provider}>
              <Td label="Provider">
                {p.is_model ? `Model (${p.provider})` : names(p.provider)}
                {p.unpriced_calls > 0 && <span className="ml-2 text-small text-error">{int(p.unpriced_calls)} with no price</span>}
              </Td>
              <Td label="Paid calls" className={num}>{int(p.paid_calls)}</Td>
              <Td label="Reused answers" className={num}>{int(p.cache_hits)}</Td>
              <Td label="Cost" className={num}>{usd(p.cost_micro_usd)}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );
}
