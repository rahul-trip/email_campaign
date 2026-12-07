/**
 * The two drawn charts, in plain HTML and one SVG line, so the text keeps its size on a phone.
 * Each is hidden from screen readers, which get the same numbers as a table.
 */
import type { Schemas } from "../../api/client";
import { cx } from "../../lib/cx";
import { shortDay } from "../../lib/format";

/** A round top for the axis, divisible by 3 so the grid lines are whole numbers. */
function ceiling(max: number): number {
  const steps = [1, 2, 4, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000];
  const step = steps.find((s) => s * 3 >= max) ?? Math.ceil(max / 3);
  return step * 3;
}

export function DailyChart({ days, records }: { days: Schemas["DayOut"][]; records: string }) {
  const top = ceiling(Math.max(1, ...days.flatMap((d) => [d.approved, d.leads])));
  const ticks = [3, 2, 1, 0].map((n) => (top / 3) * n);
  const points = days.map((d, i) => `${i + 0.5},${100 - (d.leads / top) * 100}`).join(" ");
  const marked = new Set([0, Math.floor((days.length - 1) / 2), days.length - 1]);
  const added = `${records.charAt(0).toUpperCase()}${records.slice(1)} added`;
  return (
    <>
      <ul className="mb-4 flex flex-wrap gap-x-5 gap-y-1 text-small text-ink-2">
        <li className="flex items-center gap-2">
          <span aria-hidden className="size-3 rounded-sm bg-primary" /> Approved (bars)
        </li>
        <li className="flex items-center gap-2">
          <span aria-hidden className="h-0.5 w-4 bg-muted" /> {added} (line)
        </li>
      </ul>
      <div aria-hidden className="flex gap-2">
        <div className="tnum relative h-44 w-8 shrink-0 text-right text-small text-muted">
          {ticks.map((t) => (
            <span key={t} className="absolute right-0 translate-y-1/2 leading-none" style={{ bottom: `${(t / top) * 100}%` }}>
              {t}
            </span>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div className="relative h-44">
            {ticks.map((t) => (
              <div key={t} className="absolute inset-x-0 border-t border-line" style={{ bottom: `${(t / top) * 100}%` }} />
            ))}
            <div className="absolute inset-0 flex items-end">
              {days.map((d) => (
                <div key={d.day} className="flex h-full flex-1 items-end justify-center" title={`${shortDay(d.day)}: ${d.approved} approved, ${d.leads} added`}>
                  <div className="w-3/5 max-w-6 rounded-t-sm bg-primary" style={{ height: `${(d.approved / top) * 100}%` }} />
                </div>
              ))}
            </div>
            <svg className="pointer-events-none absolute inset-0 size-full overflow-visible text-muted" viewBox={`0 0 ${days.length} 100`} preserveAspectRatio="none">
              <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
            </svg>
          </div>
          <div className="mt-2 flex justify-between text-small text-muted">
            {days.map((d, i) => (marked.has(i) ? <span key={d.day}>{shortDay(d.day)}</span> : null))}
          </div>
        </div>
      </div>
      <div className="sr-only">
        <table>
          <caption>Per day, last {days.length} days</caption>
          <thead>
            <tr>
              <th>Day</th>
              <th>Approved</th>
              <th>{added}</th>
            </tr>
          </thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.day}>
                <th>{shortDay(d.day)}</th>
                <td>{d.approved}</td>
                <td>{d.leads}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

const bandName = (start: number) => `${start} to ${start === 90 ? 100 : start + 9}`;

export function FitChart({ bands, minimum, records }: { bands: Schemas["FitOut"]["bands"]; minimum: number | null; records: string }) {
  const top = Math.max(1, ...bands.map((b) => b.count));
  return (
    <>
      <div aria-hidden>
        <div className="relative pt-6">
          <div className="flex h-36 items-end gap-1 border-b border-line-strong sm:gap-2">
            {bands.map((b) => {
              // A band the minimum cuts through counts as below: its tint never overstates.
              const below = minimum !== null && b.start < minimum;
              return (
                <div key={b.start} className="flex h-full flex-1 items-end" title={`${bandName(b.start)}: ${b.count}`}>
                  <div className={cx("w-full rounded-t-sm", below ? "bg-primary/25" : "bg-primary")} style={{ height: `${(b.count / top) * 100}%` }} />
                </div>
              );
            })}
          </div>
          {minimum !== null && (
            <div className="absolute inset-y-0 border-l-2 border-dashed border-primary" style={{ left: `${minimum}%` }}>
              <span className={cx("absolute top-0 text-small font-semibold whitespace-nowrap text-ink", minimum > 55 ? "right-2" : "left-2")}>Your minimum {minimum}</span>
            </div>
          )}
        </div>
        <div className="tnum relative mt-1 h-5 text-small text-muted">
          {[0, 20, 40, 60, 80, 100].map((n) => (
            <span key={n} className={cx("absolute", n === 0 ? "" : n === 100 ? "-translate-x-full" : "-translate-x-1/2")} style={{ left: `${n}%` }}>
              {n}
            </span>
          ))}
        </div>
      </div>
      <div className="sr-only">
        <table>
          <caption>
            Number of {records} by fit score{minimum !== null && `. Your minimum is ${minimum}`}
          </caption>
          <thead>
            <tr>
              <th>Score</th>
              <th>Number</th>
            </tr>
          </thead>
          <tbody>
            {bands.map((b) => (
              <tr key={b.start}>
                <th>{bandName(b.start)}</th>
                <td>{b.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
