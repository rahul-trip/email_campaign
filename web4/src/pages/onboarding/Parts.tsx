/** Small pieces both flows use: weighted must-haves, preset chips with a "your own words" box, the guidance rail. */
import { Check, Plus, X, type LucideIcon } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Card } from "../../ui/core";
import { cx } from "../../lib/cx";
import { ChipToggle, Input, Select, useListDraft } from "../../ui/form";
import { SpecificityMeter } from "../../ui/Meter";
import { specificity, type Brief, type Level, type Must } from "./api";
import { Tooltip } from "../../ui/Tooltip";

const WEIGHTS = [
  { value: "1", label: "Low" },
  { value: "2", label: "Medium" },
  { value: "3", label: "High" },
] as const;

/** The person's own confirmation. Saving the profile marks it confirmed, so the save waits for this. */
export function TrueCheck({ checked, onChange, about, disabled }: { checked: boolean; onChange: (on: boolean) => void; about: ReactNode; disabled?: boolean }) {
  return (
    <label className="flex cursor-pointer items-start gap-2.5 text-left pointer-coarse:min-h-11">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 size-5 shrink-0 accent-primary" />
      <span className="min-w-0">
        <span className="block text-body font-semibold text-ink">Everything here is true</span>
        <span className="block text-small text-muted">{about}</span>
      </span>
    </label>
  );
}

/** Things that must be true, each with how much it counts (1 to 3). */
export function MustHaves({ values, onChange, placeholder, label = "Must-haves" }: { values: Must[]; onChange: (v: Must[]) => void; placeholder: string; label?: string }) {
  const { draft, setDraft, add, onPaste, note } = useListDraft(values.map((m) => m.text), (items) => onChange([...values, ...items.map((text) => ({ text, weight: 2 }))]));
  return (
    <div className="space-y-2">
      {values.length === 0 && <p className="text-small text-muted">None yet. A must-have is a fact you can check, such as “runs a 24/7 support team”.</p>}
      <ul className="space-y-2">
        {values.map((m) => (
          <li key={m.text} className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface-2 px-3 py-2">
            <span className="min-w-0 flex-1 text-body text-ink">{m.text}</span>
            <Select
              aria-label={`How much “${m.text}” counts`}
              className="!w-auto min-w-28"
              value={String(m.weight)}
              onChange={(e) => onChange(values.map((x) => (x.text === m.text ? { ...x, weight: Number(e.target.value) } : x)))}
            >
              {WEIGHTS.map((w) => (
                <option key={w.value} value={w.value}>
                  {w.label}
                </option>
              ))}
            </Select>
            <button type="button" onClick={() => onChange(values.filter((x) => x.text !== m.text))} aria-label={`Remove ${m.text}`} className="inline-flex size-8 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2 pointer-coarse:size-11">
              <X className="size-4" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      <div className="flex items-center gap-2">
        <Input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onPaste={onPaste}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
          placeholder={placeholder}
          aria-label={`${label}: add`}
        />
        <Tooltip text={`Add to ${label}`}><button type="button" onClick={add} aria-label={`Add to ${label}`} className="inline-flex size-10 shrink-0 items-center justify-center rounded-control border border-line-strong text-ink-2 hover:bg-surface-2 pointer-coarse:size-11">
          <Plus className="size-4" aria-hidden />
        </button></Tooltip>
      </div>
      {note && (
        <p role="status" className="text-small text-muted">
          {note}
        </p>
      )}
    </div>
  );
}

/** Preset chips that write into one text value ("11-50, 51-200"), beside a box for the person's own words. */
export function PresetText({ label, presets, value, onChange, placeholder }: { label: string; presets: readonly string[]; value: string; onChange: (v: string) => void; placeholder: string }) {
  const tokens = value.split(",").map((t) => t.trim()).filter(Boolean);
  const toggle = (p: string) => onChange((tokens.includes(p) ? tokens.filter((t) => t !== p) : [...tokens, p]).join(", "));
  return (
    <div className="space-y-2" role="group" aria-label={label}>
      <div className="flex flex-wrap gap-2">
        {presets.map((p) => (
          <ChipToggle key={p} picked={tokens.includes(p)} onToggle={() => toggle(p)}>
            {p}
          </ChipToggle>
        ))}
      </div>
      <Input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={`${label}, in your words`} />
    </div>
  );
}

/** A group of chips that toggle values in a list. */
export function PickList({ label, options, values, onChange }: { label: string; options: readonly string[]; values: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label={label}>
      {options.map((o) => (
        <ChipToggle key={o} picked={values.includes(o)} onToggle={() => onChange(values.includes(o) ? values.filter((v) => v !== o) : [...values, o])}>
          {o}
        </ChipToggle>
      ))}
    </div>
  );
}

/** The right-hand rail of the brief and roles steps: how specific the brief is, and what the server says is missing. */
export function BriefRail({ brief, titles, gaps, extra }: { brief: Brief; titles: string[]; gaps?: string[]; extra?: ReactNode }) {
  const s = specificity(brief, titles);
  return (
    <div className="space-y-4">
      <Card className="p-4">
        <h2 className="mb-3 text-heading font-semibold text-ink">How specific this is</h2>
        <SpecificityMeter level={s.level as Level} note={s.note} />
      </Card>
      {gaps && gaps.length > 0 && (
        <Card className="p-4">
          <h2 className="mb-2 text-heading font-semibold text-ink">Still thin</h2>
          <ul className="list-disc space-y-1 pl-5 text-small text-ink-2">
            {gaps.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
          <p className="mt-3 text-small text-muted">Must-haves: what a company has to have for you (e.g. remote, Series B+).</p>
          <p className="mt-1 text-small text-muted">Rule-outs: what you'd never join (e.g. gambling).</p>
        </Card>
      )}
      {extra}
    </div>
  );
}

/** One fact per row, each with its icon and a remove button (buying signals, rule-outs, deal-breakers). */
export function RowList({ values, onChange, icon: Icon, tone = "good", placeholder, label, empty }: { values: string[]; onChange: (v: string[]) => void; icon: LucideIcon; tone?: "good" | "error"; placeholder: string; label: string; empty?: string }) {
  const { draft, setDraft, add, onPaste, note } = useListDraft(values, (items) => onChange([...values, ...items]));
  return (
    <div className="space-y-2">
      {values.length === 0 && empty && <p className="text-small text-muted">{empty}</p>}
      <ul className="space-y-2">
        {values.map((v) => (
          <li key={v} className="flex items-center gap-3 rounded-xl border border-line bg-surface-2 px-3 py-2">
            <Icon className={cx("size-4 shrink-0", tone === "error" ? "text-error" : "text-good")} aria-hidden />
            <span className="min-w-0 flex-1 text-body text-ink">{v}</span>
            <button type="button" onClick={() => onChange(values.filter((x) => x !== v))} aria-label={`Remove ${v}`} className="inline-flex size-8 items-center justify-center rounded-full text-ink-2 hover:bg-surface-3 pointer-coarse:size-11">
              <X className="size-4" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      <div className="flex items-center gap-2">
        <Input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onPaste={onPaste}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
          placeholder={placeholder}
          aria-label={`${label}: add`}
        />
        <Tooltip text={`Add to ${label}`}><button type="button" onClick={add} aria-label={`Add to ${label}`} className="inline-flex size-10 shrink-0 items-center justify-center rounded-control border border-line-strong text-ink-2 hover:bg-surface-2 pointer-coarse:size-11">
          <Plus className="size-4" aria-hidden />
        </button></Tooltip>
      </div>
      {note && (
        <p role="status" className="text-small text-muted">
          {note}
        </p>
      )}
    </div>
  );
}

/** A titled card with a count or hint at its right, the unit of the brief and roles steps. */
export function Facet({ title, aside, hint, children, className }: { title: string; aside?: ReactNode; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <Card className={cx("p-5", className)} as="section">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 className="text-heading font-semibold text-ink">{title}</h2>
        {aside && <span className="text-small text-muted">{aside}</span>}
      </div>
      {hint && <p className="-mt-2 mb-3 text-small text-muted">{hint}</p>}
      {children}
    </Card>
  );
}

export type ProofItem = { text: string; mine?: boolean };

/** Pick up to `max` things to stand on, each a checkbox card; a person adds their own. */
export function ProofPicker({ items, picked, max, onToggle, onAdd, sourceOf }: { items: string[]; picked: string[]; max: number; onToggle: (text: string) => void; onAdd: (text: string) => void; sourceOf?: (text: string) => string | undefined }) {
  const [own, setOwn] = useState("");
  const [adding, setAdding] = useState(false);
  const full = picked.length >= max;
  return (
    <div className="space-y-2">
      {items.length === 0 && <p className="text-small text-muted">Nothing found to quote yet. Add your own below.</p>}
      {items.map((t) => {
        const on = picked.includes(t);
        const blocked = !on && full;
        return (
          <label key={t} className={cx("flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border-2 px-4 py-3 transition-colors duration-150 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary", on ? "border-primary bg-surface" : "border-line bg-surface hover:bg-surface-2", blocked && "cursor-not-allowed opacity-60")}>
            <input type="checkbox" className="sr-only" checked={on} disabled={blocked} onChange={() => onToggle(t)} />
            <span aria-hidden className={cx("inline-flex size-5 shrink-0 items-center justify-center rounded border-2", on ? "border-primary bg-primary text-primary-ink" : "border-line-strong")}>
              {on && <Check className="size-3.5" />}
            </span>
            <span className="min-w-0 flex-1 text-body text-ink">{t}</span>
            {sourceOf?.(t) && <span className="rounded-full bg-surface-3 px-2.5 py-0.5 text-label font-semibold text-ink-2">{sourceOf(t)}</span>}
          </label>
        );
      })}
      {full && <p className="text-small text-muted">You have picked {max}. Untick one to choose another.</p>}
      {adding ? (
        <div className="flex items-center gap-2">
          <Input value={own} onChange={(e) => setOwn(e.target.value)} placeholder="One result or fact you can show" aria-label="Add your own" autoFocus
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                if (own.trim()) onAdd(own.trim());
                setOwn("");
                setAdding(false);
              }
            }}
          />
          <button type="button" className="min-h-10 rounded-control px-3 text-small font-semibold text-primary hover:bg-surface-2" onClick={() => { if (own.trim()) onAdd(own.trim()); setOwn(""); setAdding(false); }}>
            Add
          </button>
        </div>
      ) : (
        <button type="button" onClick={() => setAdding(true)} className="inline-flex min-h-10 items-center gap-1.5 rounded-control px-2 text-body font-semibold text-primary hover:bg-surface-2">
          <Plus className="size-4" aria-hidden /> Add your own
        </button>
      )}
    </div>
  );
}

export const wordsIn = (text: string) => (text.trim() ? text.trim().split(/\s+/).length : 0);

/** A note's shape with the picked proof and the ask highlighted. Built here from the person's own words; the real ones are written per company. */
export function NotePreview({ title, to, subject, greeting, name, opener, proof, ask, signoff, tail }: { title: string; to?: string; subject: string; greeting: string; name: string; opener: string; proof: string[]; ask: string; signoff: string; tail?: string }) {
  const body = [opener, ...proof, ask, signoff, tail ?? ""].join(" ");
  return (
    <Card className="overflow-hidden" as="section" aria-label={title}>
      <div className="flex items-center justify-between border-b border-line bg-surface-2 px-5 py-3">
        <h2 className="text-heading font-semibold text-ink">{title}</h2>
        <span className="inline-flex items-center gap-1.5 text-label font-semibold text-ink-2">
          <span aria-hidden className="size-1.5 rounded-full bg-good-dot" /> Live preview
        </span>
      </div>
      <div className="space-y-3 p-5 text-body text-ink">
        {to && <p className="text-small text-ink-2">To: {to}</p>}
        <p className="border-b border-line pb-3 text-small text-ink-2">Subject: <span className="font-semibold text-ink">{subject}</span></p>
        <p>{greeting} {name},</p>
        <p>{opener}</p>
        {proof.length > 0 ? (
          <p>
            {proof.map((p, i) => (
              <span key={p}>
                {i > 0 && " "}
                <mark className="rounded bg-primary-soft px-1 text-primary-on-soft">{p}</mark>
                {"."}
              </span>
            ))}
          </p>
        ) : (
          <p className="rounded-lg border border-dashed border-line-strong px-3 py-2 text-small text-muted">Pick a proof point and it appears here.</p>
        )}
        {ask ? <p><mark className="rounded bg-accent-mode-soft px-1 text-ink">{ask}</mark></p> : <p className="rounded-lg border border-dashed border-line-strong px-3 py-2 text-small text-muted">Choose what to ask for and it appears here.</p>}
        <p>{signoff}</p>
        {tail && <p className="border-t border-line pt-3 text-small text-muted">{tail}</p>}
      </div>
      <div className="flex items-center justify-between border-t border-line bg-surface-2 px-5 py-3 text-small text-ink-2">
        <span className="tnum font-semibold">{wordsIn(body)} words</span>
        <span>Preview only. Nothing is sent.</span>
      </div>
    </Card>
  );
}
