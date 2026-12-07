import { cx } from "../lib/cx";
import { STAGES, stageCounts } from "../lib/pipeline";

/**
 * The one stage tracker both modes share, as a list: each stage and how many records sit in it now.
 * The stage a person must act on (`attention`) is marked with a word, not only a colour.
 */
export function Stepper({ byStatus, attention }: { byStatus: Record<string, number>; attention?: string }) {
  const counts = stageCounts(byStatus);
  return (
    <ol aria-label="Pipeline" className="space-y-2">
      {STAGES.map((stage, i) => {
        const n = counts[i];
        const waiting = stage.id === attention && (n ?? 0) > 0;
        return (
          <li key={stage.id} className="flex items-baseline justify-between gap-3">
            <span className={cx("text-body", waiting ? "font-semibold text-ink" : "text-ink-2")}>{stage.label}</span>
            <span className="flex items-baseline gap-2">
              {waiting && <span className="text-label font-semibold text-attention">Waiting for you</span>}
              <span className={cx("tnum text-body font-semibold", waiting ? "text-primary-on-soft" : "text-ink")}>{n ?? "—"}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
