/**
 * The figures, each saying the period it really covers: the last 7 days or today (UTC days, from
 * the daily report), or all time. Credits are the daily report's, which counts the price per lead
 * (ADR 0045) as well as model calls, so they match the plan's usage for the same days.
 */
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { client, ok } from "../../api/client";
import { credits, percent } from "../../lib/format";
import { cx } from "../../lib/cx";
import { useMode } from "../../mode/ModeContext";
import { Block, Card } from "../../ui/core";
import { LINK } from "./parts";
import { poll } from "../../lib/poll";

type Read = { isError: boolean; data: unknown; refetch: () => unknown };
type Figure = { label: string; query: Read; value: ReactNode; note: string };

function useFigures(): Figure[] {
  const { mode, words } = useMode();
  const daily = useQuery({
    queryKey: ["report-daily", 14],
    queryFn: () =>
      ok(client.GET("/api/reports/daily", { params: { query: { days: 14 } } })),
    ...poll.lists,
  });
  const quality = useQuery({
    queryKey: ["quality"],
    queryFn: () => ok(client.GET("/api/reports/quality")),
  });
  // Fourteen days are read: the last seven are the figures, the seven before them the change.
  const days = daily.data?.days ?? [];
  const week = days.slice(-7);
  const before = days.slice(-14, -7);
  const sum = (key: "approved" | "leads" | "credits_milli") =>
    week.reduce((total, day) => total + day[key], 0);
  const lastWeek = before.reduce((total, day) => total + day.approved, 0);
  const change = sum("approved") - lastWeek;
  const streak = daily.data?.review_streak ?? 0;
  const best = Math.max(0, ...days.map((d) => d.reviewed));
  const q = quality.data;
  const job = mode === "job";
  const sent: Figure = {
    label: "Sent without an edit",
    query: quality,
    value: q?.sent ? `${q.unedited} of ${q.sent}` : "–",
    note:
      q?.unedited_share != null
        ? `All time · ${percent(q.unedited_share)}`
        : "All time · nothing sent yet",
  };
  return [
    {
      label: job ? `${words.messages} approved` : "Approved",
      query: daily,
      value: (
        <span className="flex items-end gap-3">
          {sum("approved")}
          <Sparkline values={week.map((d) => d.approved)} />
        </span>
      ),
      note: before.length ? `Last 7 days · ${change === 0 ? "same as" : `${change > 0 ? "+" : ""}${change} on`} last week` : "Last 7 days",
    },
    {
      label: `New ${words.records.toLowerCase()}`,
      query: daily,
      value: sum("leads"),
      note: "Last 7 days",
    },
    sent,
    ...(job
      ? []
      : [
          {
            label: "Reviewed today",
            query: daily,
            value: daily.data?.days.at(-1)?.reviewed ?? 0,
            note: streak > 1 ? `${streak}-day streak · best ${best}` : `Since 00:00 UTC · best ${best}`,
          },
        ]),
    {
      label: "Credits used",
      query: daily,
      value: credits(sum("credits_milli"), false),
      note: "Last 7 days",
    },
  ];
}

function Value({ figure, size }: { figure: Figure; size: string }) {
  const q = figure.query;
  if (q.data !== undefined)
    return (
      <div className={cx("tnum font-semibold text-ink", size)}>
        {figure.value}
      </div>
    );
  if (q.isError)
    return (
      <button
        type="button"
        className={LINK}
        onClick={() => void q.refetch()}
        aria-label={`Try again: ${figure.label}`}
      >
        Try again
      </button>
    );
  return <Block className="h-9 w-16" />;
}

/** Customer Search: one strip across the page. */
export function NumberStrip() {
  const figures = useFigures();
  return (
    <Card
      as="section"
      className="mb-6 overflow-hidden"
      aria-label="Your numbers"
    >
      {/* The gap shows the line colour, so the dividers hold at every width; the odd last tile spans two on a phone. */}
      <dl className="grid grid-cols-2 gap-px bg-line lg:grid-cols-5">
        {figures.map((f) => (
          <div
            key={f.label}
            className="min-w-0 bg-surface p-4 last:col-span-2 sm:p-5 lg:last:col-span-1"
          >
            <dt className="text-small text-ink-2">{f.label}</dt>
            <dd className="mt-1">
              <Value figure={f} size="text-stat" />
              <div className="mt-1 text-small text-muted">{f.note}</div>
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

/** Job Search: a card of four tiles in the right column. */
export function NumberCard() {
  const figures = useFigures();
  return (
    <Card as="section" className="p-5 sm:p-6" aria-labelledby="numbers">
      <h2 id="numbers" className="mb-3 text-heading font-semibold text-ink">
        Your numbers
      </h2>
      <dl className="grid grid-cols-2 gap-3">
        {figures.map((f) => (
          <div
            key={f.label}
            className="flex min-w-0 flex-col-reverse justify-end gap-1 rounded-xl bg-surface-2 p-3"
          >
            <dt className="text-small break-words text-ink-2">
              {f.label}
              <span className="block text-muted">{f.note}</span>
            </dt>
            <dd>
              <Value figure={f} size="text-title" />
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

/** Seven days as a small line; drawn only when some day has a number. */
function Sparkline({ values }: { values: number[] }) {
  const top = Math.max(...values, 0);
  if (values.length < 2 || top === 0) return null;
  const points = values.map((v, i) => `${(i / (values.length - 1)) * 56},${18 - (v / top) * 16}`).join(" ");
  return (
    <svg viewBox="0 0 56 20" className="mb-1.5 h-5 w-14 text-primary" aria-hidden>
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
