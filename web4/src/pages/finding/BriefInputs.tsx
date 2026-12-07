import { Check, CircleCheck, Plus, X, type LucideIcon } from "lucide-react";
import { a } from "../../mode/dictionary";
import { useState, type ReactNode } from "react";
import { cx } from "../../lib/cx";
import { Button } from "../../ui/core";
import { Input, Select } from "../../ui/form";
import type { Criterion } from "./briefModel";

/** One brief field as its own card: a title, a small note on the right, then the input (as the onboarding screens do). */
export function Panel({ title, aside, hint, children }: { title: string; aside?: ReactNode; hint?: ReactNode; children: ReactNode }) {
  return (
    <section className="card p-5" aria-label={title}>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 className="text-heading font-semibold text-ink">{title}</h2>
        {aside && <span className="text-small text-muted">{aside}</span>}
      </div>
      {hint && <p className="-mt-1 mb-3 text-small text-muted">{hint}</p>}
      {children}
    </section>
  );
}

/** A dashed "+ Add" chip that turns into a small field. */
function AddChip({ label, onAdd }: { label: string; onAdd: (v: string) => void }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const done = () => {
    const v = draft.trim();
    if (v) onAdd(v);
    setDraft("");
    setOpen(false);
  };
  if (!open)
    return (
      <button type="button" onClick={() => setOpen(true)} className="inline-flex min-h-8 items-center gap-1 rounded-full border border-dashed border-line-strong px-3 text-small font-semibold text-ink-2 hover:bg-surface-2 hover:text-ink">
        <Plus className="size-4" aria-hidden /> {label}
      </button>
    );
  return (
    <input
      autoFocus
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={done}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          done();
        }
        if (e.key === "Escape") {
          setDraft("");
          setOpen(false);
        }
      }}
      aria-label={label}
      className="min-h-8 w-44 rounded-full border border-primary bg-surface px-3 text-small text-ink"
    />
  );
}

/** Picked chips with a check; choosing one takes it away. Ends in the dashed Add chip. */
export function ChipRow({ label, values, onChange, addLabel = "Add" }: { label: string; values: string[]; onChange: (v: string[]) => void; addLabel?: string }) {
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label={label}>
      {values.map((v) => (
        <button key={v} type="button" aria-pressed onClick={() => onChange(values.filter((x) => x !== v))} title="Remove" className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-primary bg-primary-soft px-3 text-small font-semibold text-primary-on-soft hover:bg-surface-2">
          {v}
          <Check className="size-3.5" aria-hidden />
          <span className="sr-only">(selected, press to remove)</span>
        </button>
      ))}
      <AddChip label={addLabel} onAdd={(v) => !values.includes(v) && onChange([...values, v])} />
    </div>
  );
}

/** Full-width grey rows with an icon and a remove button (buying signals, rule-outs). `saved` marks new ones. */
export function RowList({ label, icon: Icon, danger, values, saved, onChange, addLabel }: { label: string; icon: LucideIcon; danger?: boolean; values: string[]; saved?: string[]; onChange: (v: string[]) => void; addLabel: string }) {
  return (
    <div className="space-y-2">
      <ul className="space-y-2" aria-label={label}>
        {values.map((v) => (
          <li key={v} className="flex min-h-10 items-center gap-3 rounded-lg bg-surface-2 px-3 text-body text-ink">
            <Icon className={cx("size-4 shrink-0", danger ? "text-error" : "text-accent-mode")} aria-hidden />
            <span className="min-w-0 flex-1">{v}</span>
            {saved && !saved.includes(v) && <span className="rounded-full bg-attention-soft px-2 text-label font-semibold text-attention">New</span>}
            <button type="button" onClick={() => onChange(values.filter((x) => x !== v))} aria-label={`Remove ${v}`} className="inline-flex size-8 items-center justify-center rounded-md text-ink-2 hover:bg-surface-3 pointer-coarse:size-11">
              <X className="size-4" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      <AddChip label={addLabel} onAdd={(v) => !values.includes(v) && onChange([...values, v])} />
    </div>
  );
}

const WEIGHT_LABEL: Record<number, string> = { 3: "High", 2: "Medium", 1: "Low" };

/** Must-haves: a check icon, the words, and a High / Medium / Low weight on the right. */
export function MustHaves({ items, onChange, noun }: { items: Criterion[]; onChange: (items: Criterion[]) => void; noun: string }) {
  const set = (i: number, patch: Partial<Criterion>) => onChange(items.map((m, j) => (j === i ? { ...m, ...patch } : m)));
  return (
    <div className="space-y-3">
      {items.length === 0 && <p className="text-small text-muted">Nothing yet. Add what must be true of {a(noun)}.</p>}
      <ul className="divide-y divide-line">
        {items.map((m, i) => (
          <li key={i} className="flex flex-wrap items-center gap-2 py-2 sm:flex-nowrap sm:gap-3">
            <CircleCheck className="size-5 shrink-0 text-accent-mode" aria-hidden />
            <Input value={m.text} onChange={(e) => set(i, { text: e.target.value })} aria-label={`Must-have ${i + 1}`} className="!w-auto min-w-0 flex-1 basis-56 border-transparent px-1 sm:basis-0" />
            <Select value={String(m.weight)} onChange={(e) => set(i, { weight: Number(e.target.value) })} aria-label={`How much must-have ${i + 1} matters`} className="!w-28 shrink-0 max-sm:ml-7">
              {[3, 2, 1].map((w) => (
                <option key={w} value={w}>
                  {WEIGHT_LABEL[w]}
                </option>
              ))}
            </Select>
            <button type="button" onClick={() => onChange(items.filter((_, j) => j !== i))} aria-label={`Remove must-have ${i + 1}`} className="inline-flex size-8 shrink-0 items-center justify-center rounded-md text-ink-2 hover:bg-surface-2 pointer-coarse:size-11">
              <X className="size-4" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      <Button variant="secondary" size="sm" onClick={() => onChange([...items, { text: "", weight: 2 }])}>
        <Plus className="size-4" aria-hidden /> Add a must-have
      </Button>
    </div>
  );
}
