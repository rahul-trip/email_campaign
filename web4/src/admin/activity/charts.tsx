/** The Activity page's own charts: heatmap, cohort table, bars. Colours come from theme tokens only. */
import type { ReactNode } from "react";
import { cx } from "../../lib/cx";

/** A tint of the accent: `share` 0..1 is the strength. Zero is the quiet surface. */
export const shade = (share: number): string =>
  share <= 0 ? "var(--surface-2)" : `color-mix(in srgb, var(--primary) ${Math.round(10 + Math.min(1, share) * 60)}%, transparent)`;

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const hour = (h: number) => String(h).padStart(2, "0");

export function ShadeLegend() {
  return (
    <div className="mt-3 flex items-center gap-2 text-label text-muted">
      <span>Low</span>
      {[0, 0.25, 0.5, 0.75, 1].map((s) => (
        <span key={s} aria-hidden className="size-3 rounded-sm" style={{ background: shade(s) }} />
      ))}
      <span>High</span>
    </div>
  );
}

/** 7 days by 24 hours, Monday first, in the viewer's local time. */
export function Heatmap({ grid }: { grid: number[][] }) {
  const max = Math.max(1, ...grid.flat());
  const total = grid.flat().reduce((a, b) => a + b, 0);
  const busiest = grid.flatMap((row, d) => row.map((v, h) => ({ v, d, h }))).sort((a, b) => b.v - a.v)[0];
  const summary = busiest && busiest.v > 0 ? `Busiest: ${DAYS[busiest.d]} ${hour(busiest.h)}:00, ${busiest.v} events.` : "No events.";
  const cols = { gridTemplateColumns: "repeat(24, minmax(0, 1fr))" };
  return (
    <div className="overflow-x-auto">
      <div role="img" aria-label={`Events by weekday and hour, ${total} in all. ${summary}`} className="min-w-[34rem]">
        <div className="flex gap-1">
          <span className="w-8 shrink-0" />
          <div className="grid flex-1 text-label text-muted" style={cols}>
            {Array.from({ length: 24 }, (_, h) => (
              <span key={h} className="text-center">{h % 4 === 0 || h === 23 ? hour(h) : ""}</span>
            ))}
          </div>
        </div>
        {grid.map((row, d) => (
          <div key={d} className="mt-0.5 flex items-center gap-1">
            <span className="w-8 shrink-0 text-label text-muted">{DAYS[d]}</span>
            <div className="grid flex-1 gap-0.5" style={cols}>
              {row.map((v, h) => (
                <span key={h} title={`${DAYS[d]} ${hour(h)}:00, ${v} ${v === 1 ? "event" : "events"}`} className="h-6 rounded-sm" style={{ background: shade(v / max) }} />
              ))}
            </div>
          </div>
        ))}
      </div>
      <ShadeLegend />
    </div>
  );
}

export function Bar({ share, className }: { share: number; className?: string }) {
  return (
    <div className={cx("h-2 w-full overflow-hidden rounded-full bg-surface-3", className)} aria-hidden>
      <div className="h-2 rounded-full bg-primary" style={{ width: `${Math.round(Math.max(0, Math.min(1, share)) * 100)}%` }} />
    </div>
  );
}

/** The cohort table: shaded cells, an em dash where the week is not reached yet. */
export function CohortTable({ rows, label }: { rows: { week: string; users: number; weeks: (number | null)[] }[]; label: ReactNode }) {
  const width = Math.max(...rows.map((r) => r.weeks.length), 1);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[30rem] border-separate border-spacing-0.5 text-small">
        <caption className="sr-only">{label}</caption>
        <thead>
          <tr className="text-label text-muted">
            <th scope="col" className="px-2 py-1 text-left font-medium">Cohort</th>
            <th scope="col" className="px-2 py-1 text-right font-medium">Users</th>
            {Array.from({ length: width }, (_, i) => (
              <th key={i} scope="col" className="px-2 py-1 text-center font-medium">W{i + 1}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.week}>
              <th scope="row" className="whitespace-nowrap px-2 py-1 text-left font-medium text-ink">{r.week}</th>
              <td className="tnum px-2 py-1 text-right text-ink-2">{r.users}</td>
              {Array.from({ length: width }, (_, i) => {
                const v = r.weeks[i] ?? null;
                return v == null ? (
                  <td key={i} className="px-2 py-1 text-center text-faint">—</td>
                ) : (
                  <td key={i} className="tnum rounded-sm px-2 py-1 text-center font-medium text-ink" style={{ background: shade(v / 100) }}>{v}%</td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
