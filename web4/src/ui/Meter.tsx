import { cx } from "../lib/cx";

export type Specificity = "broad" | "spot" | "narrow";

const ZONES: { id: Specificity; label: string }[] = [
  { id: "broad", label: "Too broad" },
  { id: "spot", label: "Spot on" },
  { id: "narrow", label: "Too narrow" },
];

/**
 * How specific a brief is, in three named zones with a marker. The zone is written out; the marker
 * is never the only signal. `note` is the plain-words reason ("About 120–180 companies match").
 */
export function SpecificityMeter({ level, note }: { level: Specificity; note?: string }) {
  return (
    <div>
      <div role="img" aria-label={`Specificity: ${ZONES.find((z) => z.id === level)?.label}`} className="grid grid-cols-3 gap-1">
        {ZONES.map((z) => (
          <div key={z.id} className="text-center">
            <div className={cx("h-2 rounded-full", z.id === level ? "bg-accent-mode" : "bg-surface-3")} />
            <div className={cx("mt-1 text-label", z.id === level ? "font-semibold text-ink" : "text-muted")}>{z.label}</div>
          </div>
        ))}
      </div>
      {note && <p className="mt-2 text-small text-ink-2">{note}</p>}
    </div>
  );
}
