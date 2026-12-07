import type { ReactNode } from "react";
import { cx } from "../lib/cx";

export type TabDef<T extends string> = { value: T; label: string; count?: number };

/**
 * Tabs with live counts. Keep the chosen tab in the address (a search param) so a reload and a
 * shared link land on the same list; the page passes `value` and `onChange`.
 */
export function Tabs<T extends string>({ tabs, value, onChange, label }: { tabs: readonly TabDef<T>[]; value: T; onChange: (value: T) => void; label: string }) {
  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap gap-1 border-b border-line">
      {tabs.map((t) => {
        const on = t.value === value;
        return (
          <button
            key={t.value}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onChange(t.value)}
            className={cx(
              "-mb-px inline-flex min-h-10 items-center gap-1.5 border-b-2 px-3 text-body font-medium transition-colors duration-150",
              on ? "border-primary text-ink" : "border-transparent text-muted hover:text-ink",
            )}
          >
            {t.label}
            {t.count !== undefined && <span className="tnum rounded-full bg-surface-3 px-2 text-label font-semibold text-ink-2">{t.count}</span>}
          </button>
        );
      })}
    </div>
  );
}

/**
 * A filter with the number of results it would give, next to its name. One that would give none is
 * disabled with the reason as its tooltip: an impossible combination is never offered.
 */
export function FilterPill({ label, count, selected, onToggle, disabledReason }: { label: string; count?: number; selected: boolean; onToggle: () => void; disabledReason?: string }) {
  const disabled = !selected && count === 0;
  return (
    <button
      type="button"
      aria-pressed={selected}
      disabled={disabled}
      title={disabled ? (disabledReason ?? "No matches with the current filters") : undefined}
      onClick={onToggle}
      className={cx(
        "inline-flex min-h-7 items-center gap-1.5 rounded-full border px-3 text-small font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50",
        selected ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink-2 hover:bg-surface-2",
      )}
    >
      {label}
      {count !== undefined && <span className="tnum text-label font-semibold text-muted">{count}</span>}
    </button>
  );
}

/**
 * Zero results never leaves a dead end: name the filter that blocks, and offer the one click that
 * removes it, with what it would show.
 */
export function ZeroResults({ blockers }: { blockers: { label: string; matches: number; remove: () => void }[] }) {
  return (
    <div className="card flex flex-col items-start gap-3 p-6">
      <div className="text-heading font-semibold text-ink">No matches with all of these filters</div>
      <div className="flex flex-wrap gap-2">
        {blockers.map((b) => (
          <button key={b.label} type="button" onClick={b.remove} className="min-h-9 rounded-control border border-line-strong bg-surface px-3 text-small font-semibold text-ink hover:bg-surface-2">
            Remove &ldquo;{b.label}&rdquo; to see <span className="tnum">{b.matches}</span> {b.matches === 1 ? "match" : "matches"}
          </button>
        ))}
      </div>
    </div>
  );
}

/** Two columns on a wide screen, one on a narrow one: a list to triage and the panel for the chosen row. */
export function MasterDetail({ list, detail }: { list: ReactNode; detail: ReactNode }) {
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(18rem,4fr)_minmax(0,8fr)]">
      <div className="min-w-0 lg:max-h-[calc(100vh-10rem)] lg:overflow-y-auto">{list}</div>
      <div className="min-w-0">{detail}</div>
    </div>
  );
}
