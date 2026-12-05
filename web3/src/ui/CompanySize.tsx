/** Which company sizes a job search wants: an "all" choice and a few more, as checkbox chips. */
import { Check } from "lucide-react";
import { useId, type ReactNode } from "react";
import { cx } from "../lib/cx";

export type SizeClass = "startup" | "scaleup" | "large";

/** The brief's `size_classes`, with what each means. None picked means any size. */
export const SIZE_CLASSES: readonly (readonly [SizeClass, string, string])[] = [
  ["startup", "Start-ups", "Fewer than 200 people"],
  ["scaleup", "Scale-ups", "200 to 2,000 people"],
  ["large", "Large companies", "More than 2,000 people or listed"],
];

/** The sizes a saved brief asks for, in order; anything unknown is dropped. */
export function sizeClasses(brief: unknown): SizeClass[] {
  const saved = (brief as { size_classes?: unknown } | null | undefined)?.size_classes;
  const picked = Array.isArray(saved) ? saved.map(String) : [];
  const known = SIZE_CLASSES.map(([key]) => key).filter((key) => picked.includes(key));
  return known.length === SIZE_CLASSES.length ? [] : known;
}

type Choice<T extends string> = readonly [T, string, string?];

/**
 * Chips of which any number can be picked, plus one that means "all of them" (an empty value).
 * Picking "all" clears the rest; picking every other one, or taking the last one away, is "all" again.
 */
export function ChoiceChips<T extends string>({ label, all, options, value, onChange, note, className, testId, badge }: { label: string; all: string; options: readonly Choice<T>[]; value: readonly T[]; onChange: (value: T[]) => void; note?: string; className?: string; testId?: string; /** Beside the label: where the value came from. */ badge?: ReactNode }) {
  const id = useId();
  const toggle = (key: T) => {
    const next = options.map(([k]) => k).filter((k) => (k === key ? !value.includes(k) : value.includes(k)));
    onChange(next.length === options.length ? [] : next);
  };
  return (
    <fieldset aria-describedby={note ? `${id}-note` : undefined} className={cx("min-w-0", className)} data-testid={testId}>
      <legend className="float-left text-small font-semibold text-ink">{label}</legend>
      {badge && <span className="float-right">{badge}</span>}
      <div className="clear-both flex flex-wrap gap-2 pt-2">
        <Chip label={all} on={value.length === 0} onChange={() => onChange([])} />
        {options.map(([key, text, hint]) => (
          <Chip key={key} label={text} hint={hint} on={value.includes(key)} onChange={() => toggle(key)} />
        ))}
      </div>
      {note && (
        <p id={`${id}-note`} className="mt-2 text-small text-muted">
          {note}
        </p>
      )}
    </fieldset>
  );
}

function Chip({ label, hint, on, onChange }: { label: string; hint?: string; on: boolean; onChange: () => void }) {
  return (
    <label
      className={cx(
        "relative flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary",
        on ? "border-primary bg-primary-soft" : "border-line-strong bg-surface hover:bg-surface-2",
      )}
    >
      <input type="checkbox" checked={on} onChange={onChange} className="absolute inset-0 cursor-pointer opacity-0" />
      <Check className={cx("size-3.5 shrink-0 text-primary-on-soft", !on && "invisible")} aria-hidden />
      <span className="min-w-0 leading-tight">
        <span className={cx("block text-small font-semibold", on ? "text-primary-on-soft" : "text-ink")}>{label}</span>
        {hint && <span className="block text-small text-muted">{hint}</span>}
      </span>
    </label>
  );
}

export const SIZE_NOTE = "We only suggest companies of the sizes you pick. Big companies' engineering teams in India and Europe are included when you choose Large.";

/** The "Company size" group of a job search. */
export function CompanySize({ value, onChange, className, badge }: { value: readonly SizeClass[]; onChange: (value: SizeClass[]) => void; className?: string; badge?: ReactNode }) {
  return <ChoiceChips label="Company size" all="All sizes" options={SIZE_CLASSES} value={value} onChange={onChange} note={SIZE_NOTE} className={className} testId="company-size" badge={badge} />;
}
