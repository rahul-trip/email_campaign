/**
 * The parts of the staff Analytics pages that need no chart library: tabs, numbers, day lists and
 * the CSV export. Kept apart from `charts.tsx` so the Vendors page can use the tabs without
 * loading recharts.
 */
import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { cx } from "../../lib/cx";

export type Tab = { id: string; label: string };

/** Tabs with the keyboard pattern: arrows move between them, the selected one is the only stop. */
export function Tabs({ tabs, value, onChange, label, panelId }: { tabs: readonly Tab[]; value: string; onChange: (id: string) => void; label: string; panelId: string }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const move = (event: KeyboardEvent, index: number) => {
    const next = event.key === "ArrowRight" ? index + 1 : event.key === "ArrowLeft" ? index - 1 : event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : null;
    if (next === null) return;
    event.preventDefault();
    const target = (next + tabs.length) % tabs.length;
    onChange(tabs[target]!.id);
    refs.current[target]?.focus();
  };
  return (
    <div role="tablist" aria-label={label} className="flex gap-1 overflow-x-auto border-b border-line">
      {tabs.map((t, i) => (
        <button
          key={t.id}
          ref={(el) => {
            refs.current[i] = el;
          }}
          type="button"
          role="tab"
          id={`${panelId}-tab-${t.id}`}
          aria-selected={t.id === value}
          aria-controls={panelId}
          tabIndex={t.id === value ? 0 : -1}
          onClick={() => onChange(t.id)}
          onKeyDown={(e) => move(e, i)}
          className={cx(
            "-mb-px min-h-10 shrink-0 border-b-2 px-3 text-body font-semibold transition-colors duration-150",
            t.id === value ? "border-primary text-primary-on-soft" : "border-transparent text-muted hover:text-ink",
          )}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

export const PERIODS = [
  { value: "7", label: "7 days" },
  { value: "30", label: "30 days" },
  { value: "90", label: "90 days" },
  { value: "365", label: "365 days" },
] as const;

export const int = (n: number | null | undefined): string => (n ?? 0).toLocaleString();
export const seconds = (ms: number | null | undefined): string => (ms == null ? "–" : ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`);
export const rate = (part: number, whole: number): number => (whole > 0 ? part / whole : 0);
export const pct = (share: number | null | undefined, digits = 1): string => (share == null ? "–" : `${(share * 100).toFixed(digits)}%`);

/** Every day of the period as "YYYY-MM-DD", oldest first, so a quiet day is a zero and not a gap. */
export function dayList(since: string, days: number): string[] {
  const start = new Date(`${since.slice(0, 10)}T00:00:00Z`);
  return Array.from({ length: days + 1 }, (_, i) => new Date(start.getTime() + i * 86_400_000).toISOString().slice(0, 10));
}

export const dayLabel = (iso: string): string =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });

/** Group rows by a key. */
export function groupBy<T>(rows: readonly T[], key: (row: T) => string): Map<string, T[]> {
  const out = new Map<string, T[]>();
  for (const r of rows) out.set(key(r), [...(out.get(key(r)) ?? []), r]);
  return out;
}

export type CsvTable = {
  name: string;
  headers: string[];
  rows: (string | number | null)[][];
};

/** The visible table as a CSV file, made in the browser. */
export function downloadCsv({ name, headers, rows }: CsvTable) {
  const cell = (v: string | number | null) => {
    const text = v === null ? "" : String(v);
    return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  };
  const body = [headers, ...rows].map((r) => r.map(cell).join(",")).join("\n");
  const url = URL.createObjectURL(new Blob([body], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

/** A card with a title and a line on its right. */
export function ChartCard({ title, aside, children, className }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("card p-5", className)} aria-label={title}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-heading font-semibold text-ink">{title}</h3>
        {aside && <div className="text-small text-muted">{aside}</div>}
      </div>
      {children}
    </section>
  );
}

/** A figure with its name, for the tiles at the top of a tab. */
export function Figure({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "error" }) {
  return (
    <div className="card p-4">
      <div className="text-small text-muted">{label}</div>
      <div className={cx("tnum mt-1 text-title font-semibold", tone === "error" ? "text-error" : "text-ink")}>{value}</div>
      {hint && <div className="mt-0.5 text-small text-muted">{hint}</div>}
    </div>
  );
}
