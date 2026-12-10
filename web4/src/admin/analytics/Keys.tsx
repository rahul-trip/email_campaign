/**
 * Vendors and keys, Keys tab: every key slot with its state, balance and use over a period; a row
 * opens a panel with that key's calls, errors, latency and cost per day, and a day-by-day strip of
 * whether it was working or refusing. No refusal counts or reasons are shown anywhere (ADR 0058).
 * Staff only; loaded lazily with recharts.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Zap } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { cx } from "../../lib/cx";
import { usd } from "../../lib/format";
import { Button, Empty } from "../../ui/core";
import { Segmented, Select } from "../../ui/form";
import { Gate, Pill, Problem, SortTh, Table, Td, Th, When, useSort } from "../kit";
import { LinesChart, Spark, StackedChart, ZoomBar, ZoomProvider, type Series } from "./charts";
import { PERIODS, dayLabel, dayList, int, pct, rate, seconds } from "./ui";

type Key = Schemas["KeyAnalyticsOut"];
/** Dollars to the cent, for axis ticks and tooltips: $0.05, $0.11. */
const money = (n: number): string => `$${n.toFixed(2)}`;
const id = (k: Key) => `${k.vendor}:${k.slot}`;
const STATE = {
  ok: { tone: "good", word: "Live" },
  empty: { tone: "error", word: "Out of credit" },
  refused: { tone: "attention", word: "Needs check" },
  unknown: { tone: "muted", word: "Unknown" },
} as const;
const stateOf = (k: Key) => (k.paused ? ({ tone: "error", word: "Paused" } as const) : STATE[k.state ?? "unknown"]);

export default function KeysTab() {
  const [days, setDays] = useState("30");
  const [vendor, setVendor] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["admin", "analytics", "keys", days],
    queryFn: () =>
      ok(
        client.GET("/api/admin/analytics/keys", {
          params: { query: { days: Number(days) } },
        }),
      ),
  });
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <Segmented label="Period" value={days} onChange={setDays} options={PERIODS} />
        <div className="w-48">
          <Select aria-label="Vendor" value={vendor} onChange={(e) => setVendor(e.target.value)}>
            <option value="">All vendors</option>
            {[...new Map((q.data?.keys ?? []).map((k) => [k.vendor, k.vendor_name])).entries()].map(([code, name]) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </Select>
        </div>
        {q.data && <Summary keys={q.data.keys.filter((k) => !vendor || k.vendor === vendor)} />}
      </div>
      <Gate query={q} rows={6}>
        {(data) => {
          const keys = data.keys.filter((k) => !vendor || k.vendor === vendor);
          if (keys.length === 0) return <Empty title="No keys in the database">Add keys on the Vendors tab. Keys read from the environment are not listed here.</Empty>;
          const open = keys.find((k) => id(k) === picked) ?? null;
          return (
            <div className={cx("grid gap-4", open && "xl:grid-cols-[minmax(0,1fr)_420px]")}>
              <KeyTable keys={keys} days={data} picked={picked} onPick={(k) => setPicked(picked === id(k) ? null : id(k))} />
              {open && (
                <ZoomProvider key={`${id(open)}|${days}`}>
                  <KeyPanel k={open} since={data.since} days={data.days} onClose={() => setPicked(null)} />
                </ZoomProvider>
              )}
            </div>
          );
        }}
      </Gate>
    </>
  );
}

/** A short word for the table; the panel has the vendor's full text. */
function shortBalance(k: Key): string {
  if (k.state === "refused") return "Refused";
  if (k.state === "empty") return "Out of credit";
  const text = k.balance ?? "";
  return text.length > 18 ? "–" : text || "–";
}

function Summary({ keys }: { keys: Key[] }) {
  const count = (state: Key["state"]) => keys.filter((k) => !k.paused && k.state === state).length;
  const parts = [`${keys.length} key ${keys.length === 1 ? "slot" : "slots"}`, `${count("ok")} live`];
  if (count("refused")) parts.push(`${count("refused")} needs check`);
  if (count("empty")) parts.push(`${count("empty")} out of credit`);
  if (keys.some((k) => k.paused)) parts.push(`${keys.filter((k) => k.paused).length} paused`);
  return (
    <p className="ml-auto text-small text-muted" role="status">
      {parts.join(" · ")}
    </p>
  );
}

function KeyTable({ keys, days, picked, onPick }: { keys: Key[]; days: Schemas["AnalyticsKeysOut"]; picked: string | null; onPick: (k: Key) => void }) {
  const list = dayList(days.since, days.days);
  const sort = useSort<Key>(
    {
      vendor: (k) => k.vendor_name,
      slot: (k) => k.slot,
      state: (k) => stateOf(k).word,
      calls: (k) => k.total.calls,
      errors: (k) => rate(k.total.errors, k.total.calls),
      p95: (k) => k.total.p95_ms,
      cost: (k) => k.total.cost_micro_usd,
      used: (k) => k.last_used,
    },
    { key: "vendor", dir: "ascending" },
  );
  return (
    <Table className="[&_td]:whitespace-nowrap">
      <thead>
        <tr>
          <SortTh label="Vendor" id="vendor" s={sort} />
          <SortTh label="Slot" id="slot" s={sort} />
          <Th>Key</Th>
          <SortTh label="State" id="state" s={sort} />
          <Th className="text-right">Balance</Th>
          <SortTh label="Calls" id="calls" s={sort} className="text-right" />
          <SortTh label="Error rate" id="errors" s={sort} className="text-right" />
          <SortTh label="p95" id="p95" s={sort} className="text-right" />
          <SortTh label="Cost" id="cost" s={sort} className="text-right" />
          <SortTh label="Last used" id="used" s={sort} />
          <Th className="text-right">Trend</Th>
        </tr>
      </thead>
      <tbody>
        {sort.apply(keys).map((k) => {
          const s = stateOf(k);
          const on = picked === id(k);
          return (
            <tr key={id(k)} onClick={() => onPick(k)} className={cx("cursor-pointer hover:bg-surface-2", on && "bg-primary-soft")}>
              <Td label="Vendor">
                <button
                  type="button"
                  aria-pressed={on}
                  onClick={(e) => {
                    e.stopPropagation();
                    onPick(k);
                  }}
                  className="-mx-1 min-h-8 rounded px-1 text-left font-semibold hover:underline"
                >
                  {k.vendor_name}
                </button>
              </Td>
              <Td label="Slot" className="text-muted">
                key {k.slot}
              </Td>
              <Td label="Key" className="font-mono text-small">
                {k.key}
              </Td>
              <Td label="State">
                <Pill tone={s.tone}>{s.word}</Pill>
              </Td>
              <Td label="Balance" className={cx("tnum text-right", k.state === "empty" && "font-semibold text-error")}>
                {shortBalance(k)}
              </Td>
              <Td label="Calls" className="tnum text-right">
                {int(k.total.calls)}
              </Td>
              <Td label="Error rate" className="tnum text-right">
                {k.total.calls ? pct(rate(k.total.errors, k.total.calls)) : "–"}
              </Td>
              <Td label="p95" className="tnum text-right">
                {seconds(k.total.p95_ms)}
              </Td>
              <Td label="Cost" className="tnum text-right">
                {usd(k.total.cost_micro_usd)}
              </Td>
              <Td label="Last used" className="text-muted">
                <When iso={k.last_used} />
              </Td>
              <Td label="Trend" className="text-right">
                <Spark values={list.map((d) => k.series.find((r) => r.day === d)?.calls ?? 0)} labels={list} label={`${k.vendor_name} key ${k.slot} calls per day`} />
              </Td>
            </tr>
          );
        })}
      </tbody>
    </Table>
  );
}

const WORKING: Record<string, { word: string; fill: string }> = {
  working: { word: "working", fill: "var(--good-dot)" },
  refusing: { word: "refusing", fill: "var(--error-dot)" },
  idle: { word: "idle", fill: "var(--line-strong)" },
};

function KeyPanel({ k, since, days, onClose }: { k: Key; since: string; days: number; onClose: () => void }) {
  const list = dayList(since, days);
  const by = new Map(k.series.map((r) => [r.day, r]));
  const data = list.map((day) => {
    const r = by.get(day);
    return {
      day,
      found: r?.hits ?? 0,
      notFound: r?.misses ?? 0,
      errors: r?.errors ?? 0,
      errorRate: r && r.calls ? r.errors / r.calls : null,
      p95: r?.p95_ms ?? null,
      cost: (r?.cost_micro_usd ?? 0) / 1e6,
    };
  });
  const calls: Series[] = [
    { key: "found", label: "Found", color: "var(--chart-3)" },
    { key: "notFound", label: "Not found", color: "var(--chart-5)" },
    { key: "errors", label: "Errors", color: "var(--chart-6)" },
  ];
  const s = stateOf(k);
  const test = useMutation({
    mutationFn: () =>
      ok(
        client.POST("/api/admin/vendors/{vendor}/test", {
          params: { path: { vendor: k.vendor }, query: { slot: k.slot } },
        }),
      ),
  });
  return (
    <aside aria-label={`${k.vendor_name} key ${k.slot}`} className="card space-y-4 p-4 xl:sticky xl:top-[100px] xl:self-start">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-heading font-semibold text-ink">
            {k.vendor_name} · key {k.slot} · <span className="font-mono">{k.key}</span>
          </h3>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-small text-muted">
            <Pill tone={s.tone}>{s.word}</Pill>
            {k.balance && (
              <span>
                Balance: <b className="text-ink">{k.balance}</b>
              </span>
            )}
          </div>
        </div>
        <div className="flex gap-1">
          <Button variant="secondary" size="sm" busy={test.isPending} onClick={() => test.mutate()}>
            <Zap className="size-4" aria-hidden /> Test key
          </Button>
          <Button variant="tertiary" size="sm" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
      {test.data && (
        <p role="status" className={cx("text-small", test.data.ok === false ? "text-error" : test.data.ok ? "text-good" : "text-muted")}>
          {test.data.message}
        </p>
      )}
      <Problem error={test.error} />
      <ZoomBar />
      <div>
        <h4 className="mb-1 text-body font-semibold text-ink">Calls per day</h4>
        <StackedChart kind="bar" data={data} series={calls} label="Calls per day: found, not found, errors" height={180} />
      </div>
      <div>
        <h4 className="mb-1 text-body font-semibold text-ink">Error rate and p95 latency per day</h4>
        <LinesChart data={data} series={[{ key: "errorRate", label: "Error rate", color: "var(--chart-6)" }]} fmt={(n) => pct(n, 1)} label="Error rate per day" height={130} legend={false} />
        <LinesChart data={data} series={[{ key: "p95", label: "p95 latency", color: "var(--chart-2)" }]} fmt={(n) => seconds(n)} label="p95 latency per day" height={130} legend={false} />
      </div>
      <div>
        <h4 className="mb-1 text-body font-semibold text-ink">Cost per day</h4>
        <LinesChart data={data} series={[{ key: "cost", label: "Cost", color: "var(--chart-1)" }]} fmt={money} label="Cost per day" height={130} legend={false} />
      </div>
      <StatusStrip k={k} />
    </aside>
  );
}

/** One square a day: working, refusing or idle. A word comes with each square, never only a colour. */
function StatusStrip({ k }: { k: Key }) {
  return (
    <div>
      <h4 className="mb-1 text-body font-semibold text-ink">Day by day</h4>
      <ul aria-label="Status of the key, day by day" className="flex gap-0.5" data-testid="status-strip">
        {k.daily_status.map((d) => (
          <li key={d.day} title={`${dayLabel(d.day)}: ${WORKING[d.status]!.word}`} className="h-6 min-w-1 flex-1 rounded-sm" style={{ background: WORKING[d.status]!.fill }}>
            <span className="sr-only">{`${dayLabel(d.day)}: ${WORKING[d.status]!.word}`}</span>
          </li>
        ))}
      </ul>
      <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-small text-muted">
        {Object.entries(WORKING).map(([key, v]) => (
          <span key={key} className="inline-flex items-center gap-1.5">
            <span aria-hidden className="size-2.5 rounded-sm" style={{ background: v.fill }} />
            {v.word[0]!.toUpperCase() + v.word.slice(1)}
          </span>
        ))}
      </div>
      <p className="mt-1 text-small text-ink-2">
        {k.refusing_since ? `Refusing since ${dayLabel(k.refusing_since)}.` : k.working_since ? `Working again since ${dayLabel(k.working_since)}.` : "Working in this period."}
      </p>
    </div>
  );
}
