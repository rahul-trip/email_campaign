/**
 * The left pane's pieces: one card per part of the page, its editor, and the amber block for a
 * claim the profile does not back. Limits come from the server (ProofPageOut.limits).
 */
import { AlertTriangle, ArrowDown, ArrowUp, Eye, EyeOff, Pencil, Plus, Trash2 } from "lucide-react";
import { useId, type ReactNode } from "react";
import { cx } from "../../lib/cx";
import { useTrack } from "../../lib/track";
import { PROOF_WORDS } from "../../lib/words";
import { Button } from "../../ui/core";
import { ChipEditor, Input, Textarea, inputClass } from "../../ui/form";
import { claimOf, type Choices, type Content, type DoneDraft, type Draft, type Figure, type Warning } from "./model";
import { Tooltip } from "../../ui/Tooltip";

// ------------------------------------------------------------------ the card

export function PartCard({
  title,
  summary,
  open,
  onToggle,
  aside,
  error,
  children,
  below,
}: {
  title: string;
  summary?: ReactNode;
  open: boolean;
  onToggle: () => void;
  aside?: ReactNode;
  error?: string | null;
  children: ReactNode;
  /** Shown under the part whether it is open or not (the claims it holds). */
  below?: ReactNode;
}) {
  const id = useId();
  return (
    <section className={cx("rounded-card border bg-surface p-4", error ? "border-error/60" : open ? "border-line-strong shadow-1" : "border-line")} aria-labelledby={`${id}-t`}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <h3 id={`${id}-t`} className="text-heading font-semibold text-ink">
            {title}
          </h3>
          {!open && summary && <div className="mt-0.5 line-clamp-2 text-small text-muted">{summary}</div>}
        </div>
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={open}
          aria-controls={`${id}-b`}
          aria-label={open ? `Close ${title}` : `Edit ${title}`}
          className={cx("inline-flex size-10 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-surface-2 hover:text-ink disabled:cursor-not-allowed disabled:opacity-50", open && "bg-surface-2 text-ink")}
        >
          <Pencil className="size-4.5" aria-hidden />
        </button>
        {aside}
      </div>
      {open && (
        <div id={`${id}-b`} className="mt-3 space-y-3">
          {children}
        </div>
      )}
      {error && (
        <p role="alert" className="mt-3 flex items-start gap-1.5 text-small text-error">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {error}
        </p>
      )}
      {below}
    </section>
  );
}

/** The amber block under a part whose text holds a claim the profile does not give. */
export function ClaimBlock({ warning, onRemove }: { warning: Warning; onRemove: () => void }) {
  const claim = claimOf(warning.text) ?? warning.text;
  return (
    <div role="status" className="mt-3 flex items-start gap-3 rounded-xl border border-attention-dot/40 bg-attention-soft px-4 py-3">
      <AlertTriangle className="mt-0.5 size-5 shrink-0 text-attention" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-body text-ink">“{claim}” — your profile doesn't say this.</p>
        <Button variant="tertiary" size="sm" className="-ml-3 mt-1" onClick={onRemove}>
          Remove the claim
        </Button>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ small editors

/** A text with its length limit counted as the person types. */
export function LimitedText({ label, value, onChange, max, rows = 3, single, placeholder }: { label: string; value: string; onChange: (v: string) => void; max: number; rows?: number; single?: boolean; placeholder?: string }) {
  const id = useId();
  const over = max > 0 && value.trim().length > max;
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-small font-semibold text-ink-2">
          {label}
        </label>
        {max > 0 && (
          <span id={`${id}-n`} className={cx("tnum text-label", over ? "font-semibold text-error" : "text-muted")}>
            {value.trim().length} / {max}
          </span>
        )}
      </div>
      {single ? (
        <Input id={id} value={value} onChange={(e) => onChange(e.target.value)} aria-describedby={`${id}-n`} aria-invalid={over || undefined} placeholder={placeholder} />
      ) : (
        <Textarea id={id} rows={rows} value={value} onChange={(e) => onChange(e.target.value)} aria-describedby={`${id}-n`} aria-invalid={over || undefined} placeholder={placeholder} className="min-h-0" />
      )}
      {over && <p className="mt-1 text-small text-error">Keep it to {max} characters.</p>}
    </div>
  );
}

/** Move up, move down and remove for one item of a list the page keeps in order. */
function ItemTools({ n, count, name, onMove, onRemove, canRemove = true }: { n: number; count: number; name: string; onMove: (to: number) => void; onRemove: () => void; canRemove?: boolean }) {
  const tool = "inline-flex size-8 items-center justify-center rounded-lg text-ink-2 hover:bg-surface-2 hover:text-ink disabled:cursor-not-allowed disabled:opacity-40";
  return (
    <div className="flex shrink-0 items-center gap-0.5">
      <button type="button" className={tool} disabled={n === 0} onClick={() => onMove(n - 1)} aria-label={`Move ${name} up`}>
        <ArrowUp className="size-4" aria-hidden />
      </button>
      <button type="button" className={tool} disabled={n === count - 1} onClick={() => onMove(n + 1)} aria-label={`Move ${name} down`}>
        <ArrowDown className="size-4" aria-hidden />
      </button>
      <Tooltip text={`Remove ${name}`}><button type="button" className={tool} disabled={!canRemove} onClick={onRemove} aria-label={`Remove ${name}`}>
        <Trash2 className="size-4" aria-hidden />
      </button></Tooltip>
    </div>
  );
}

export const move = <T,>(list: T[], from: number, to: number): T[] => {
  const out = list.slice();
  const [item] = out.splice(from, 1);
  out.splice(to, 0, item);
  return out;
};

const Count = ({ n, max, what }: { n: number; max: number; what: string }) => (
  <p className="tnum text-small text-muted">
    {n} of {max} {what}
  </p>
);

// ------------------------------------------------------------------ the parts' editors

type L = Record<string, unknown> | undefined;
const num = (l: L, ...path: string[]) => {
  let at: unknown = l;
  for (const k of path) at = at && typeof at === "object" ? (at as Record<string, unknown>)[k] : undefined;
  return typeof at === "number" ? at : 0;
};

export function WorkEditor({ draft, set, limits, choices, company }: { draft: Draft; set: (done: DoneDraft[]) => void; limits: L; choices: Choices | undefined; company: string }) {
  const max = num(limits, "done", "max");
  const items = draft.done;
  const patch = (n: number, p: Partial<DoneDraft>) => set(items.map((x, i) => (i === n ? { ...x, ...p } : x)));
  const onPage = new Set(items.map((x) => x.title.trim().toLowerCase()));
  const offered = choices?.achievements ?? [];
  const full = items.length >= max;
  const { track, corporate } = useTrack();
  return (
    <>
      {items.map((x, n) => (
        <fieldset key={x.key} className="space-y-3 rounded-xl border border-line p-3">
          <div className="flex items-center justify-between gap-2">
            <legend className="text-small font-semibold text-ink-2">Piece of work {n + 1}</legend>
            <ItemTools n={n} count={items.length} name={`piece of work ${n + 1}`} canRemove={items.length > 1} onMove={(to) => set(move(items, n, to))} onRemove={() => set(items.filter((_, i) => i !== n))} />
          </div>
          <LimitedText single label="Title" value={x.title} max={num(limits, "done", "title")} onChange={(v) => patch(n, { title: v })} />
          <LimitedText label="What you did" value={x.text} max={num(limits, "done", "text")} onChange={(v) => patch(n, { text: v })} />
          <LimitedText single label={corporate ? `What ${company} does that it relates to` : `What ${company} builds that it relates to`} value={x.match} max={num(limits, "done", "match")} onChange={(v) => patch(n, { match: v })} />
          <div className="grid grid-cols-[6rem_minmax(0,1fr)] gap-2">
            <LimitedText single label="Figure" value={x.metric.value} max={num(limits, "done", "metric", "value")} onChange={(v) => patch(n, { metric: { ...x.metric, value: v } })} />
            <LimitedText single label="What it counts" value={x.metric.label} max={num(limits, "done", "metric", "label")} onChange={(v) => patch(n, { metric: { ...x.metric, label: v } })} />
          </div>
          <details className="rounded-lg bg-surface-2 px-3 py-2">
            <summary className="cursor-pointer text-small font-semibold text-ink-2">{PROOF_WORDS[track].how}</summary>
            <div className="mt-2 space-y-2">
              <LimitedText rows={2} label="The problem" value={x.how.problem} max={num(limits, "done", "how", "problem")} onChange={(v) => patch(n, { how: { ...x.how, problem: v } })} />
              <LimitedText rows={2} label="What I did" value={x.how.did} max={num(limits, "done", "how", "did")} onChange={(v) => patch(n, { how: { ...x.how, did: v } })} />
              <LimitedText rows={2} label="The trade-off" value={x.how.tradeoff} max={num(limits, "done", "how", "tradeoff")} onChange={(v) => patch(n, { how: { ...x.how, tradeoff: v } })} />
            </div>
          </details>
          <LinkField label="Link to the code or write-up (https)" value={x.source} onChange={(v) => patch(n, { source: v })} />
        </fieldset>
      ))}
      <Count n={items.length} max={max} what="chosen" />
      {offered.length > 0 && (
        <div>
          <p className="mb-1 text-small font-semibold text-ink-2">Choose projects from your profile</p>
          <ul className="divide-y divide-line rounded-xl border border-line">
            {offered.map((a) => {
              const there = onPage.has(a.title.trim().toLowerCase());
              return (
                <li key={a.n} className="flex items-start gap-3 px-3 py-2">
                  <div className="min-w-0 flex-1">
                    <div className="text-body font-semibold text-ink">{a.title || "Untitled"}</div>
                    <div className="line-clamp-2 text-small text-muted">{a.text}</div>
                  </div>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={there || full}
                    title={there ? "Already on the page" : full ? `The page holds ${max} at most` : undefined}
                    onClick={() => set([...items, { key: `a${a.n}-${Date.now()}`, achievement: a.n, title: a.title, text: a.text, match: "", metric: { value: "", label: "" }, how: { problem: "", did: "", tradeoff: "" }, source: "" }])}
                  >
                    {there ? "On the page" : "Add"}
                  </Button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      <Button size="sm" variant="tertiary" disabled={full} onClick={() => set([...items, { key: `w${Date.now()}`, title: "", text: "", match: "", metric: { value: "", label: "" }, how: { problem: "", did: "", tradeoff: "" }, source: "" }])}>
        <Plus className="size-4" aria-hidden /> Write one yourself
      </Button>
    </>
  );
}

function LinkField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-small font-semibold text-ink-2">
        {label}
      </label>
      <input id={id} type="url" inputMode="url" placeholder="https://" value={value} onChange={(e) => onChange(e.target.value)} className={cx(inputClass, "font-mono text-small")} />
    </div>
  );
}

export function FiguresEditor({ items, set, limits }: { items: Figure[]; set: (f: Figure[]) => void; limits: L }) {
  const max = num(limits, "figures", "max");
  return (
    <>
      {items.map((f, n) => (
        <div key={n} className="flex items-end gap-2">
          <div className="grid flex-1 grid-cols-[6rem_minmax(0,1fr)] gap-2">
            <LimitedText single label="Figure" value={f.value} max={num(limits, "figures", "value")} onChange={(v) => set(items.map((x, i) => (i === n ? { ...x, value: v } : x)))} />
            <LimitedText single label="What it counts" value={f.label} max={num(limits, "figures", "label")} onChange={(v) => set(items.map((x, i) => (i === n ? { ...x, label: v } : x)))} />
          </div>
          <ItemTools n={n} count={items.length} name={`figure ${n + 1}`} onMove={(to) => set(move(items, n, to))} onRemove={() => set(items.filter((_, i) => i !== n))} />
        </div>
      ))}
      <Count n={items.length} max={max} what="figures" />
      <Button size="sm" variant="tertiary" disabled={items.length >= max} onClick={() => set([...items, { value: "", label: "" }])}>
        <Plus className="size-4" aria-hidden /> Add a figure
      </Button>
    </>
  );
}

export function TechEditor({ items, set, limits }: { items: string[]; set: (t: string[]) => void; limits: L }) {
  const max = num(limits, "shared_tech", "max");
  const long = items.filter((t) => t.length > num(limits, "shared_tech", "name"));
  return (
    <>
      <ChipEditor label="Technology on both sides" values={items} onChange={(v) => set(v.slice(0, max))} doubtful={long} placeholder="Add a name" />
      <Count n={items.length} max={max} what="names" />
      {long.length > 0 && <p className="text-small text-error">Keep each name to {num(limits, "shared_tech", "name")} characters.</p>}
    </>
  );
}

export function RecordEditor({ record, set, limits, source }: { record: NonNullable<Draft["record"]>; set: (r: Draft["record"]) => void; limits: L; source: Content["record"] extends infer R ? (R extends { source?: infer S } ? S : null) : null }) {
  const max = num(limits, "record", "items");
  const items = record.items;
  return (
    <>
      <LimitedText single label="What is counted (stars, downloads…)" value={record.unit} max={num(limits, "record", "unit")} onChange={(v) => set({ ...record, unit: v })} />
      {items.map((f, n) => (
        <div key={n} className="flex items-end gap-2">
          <div className="grid flex-1 grid-cols-[minmax(0,1fr)_6rem] gap-2">
            <LimitedText single label="Project" value={f.label} max={num(limits, "record", "label")} onChange={(v) => set({ ...record, items: items.map((x, i) => (i === n ? { ...x, label: v } : x)) })} />
            <LimitedText single label="Count" value={f.value} max={num(limits, "record", "value")} onChange={(v) => set({ ...record, items: items.map((x, i) => (i === n ? { ...x, value: v } : x)) })} />
          </div>
          <ItemTools n={n} count={items.length} name={`project ${n + 1}`} onMove={(to) => set({ ...record, items: move(items, n, to) })} onRemove={() => set({ ...record, items: items.filter((_, i) => i !== n) })} />
        </div>
      ))}
      <Count n={items.length} max={max} what="projects" />
      <LimitedText single label="Where it can be checked (optional)" placeholder="https://" value={record.source} max={1000} onChange={(v) => set({ ...record, source: v })} />
      {source && <p className="text-small text-muted">Counted on {source.label || source.url}. Counts stay as that one source states them.</p>}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="tertiary" disabled={items.length >= max} onClick={() => set({ ...record, items: [...items, { label: "", value: "" }] })}>
          <Plus className="size-4" aria-hidden /> Add a project
        </Button>
        <Button size="sm" variant="tertiary" onClick={() => set(null)}>
          <Trash2 className="size-4" aria-hidden /> Take the record off the page
        </Button>
      </div>
    </>
  );
}

export function RolesEditor({ items, set, limits }: { items: Draft["open_roles"]; set: (r: Draft["open_roles"]) => void; limits: L }) {
  const max = num(limits, "open_roles", "max");
  return (
    <>
      {items.map((r, n) => (
        <div key={n} className="space-y-2 rounded-xl border border-line p-3">
          <div className="flex items-start gap-2">
            <div className="flex-1">
              <LimitedText single label="Role title" value={r.title} max={num(limits, "open_roles", "title")} onChange={(v) => set(items.map((x, i) => (i === n ? { ...x, title: v } : x)))} />
            </div>
            <ItemTools n={n} count={items.length} name={`role ${n + 1}`} onMove={(to) => set(move(items, n, to))} onRemove={() => set(items.filter((_, i) => i !== n))} />
          </div>
          <LinkField label="Where it is posted (https)" value={r.url} onChange={(v) => set(items.map((x, i) => (i === n ? { ...x, url: v } : x)))} />
        </div>
      ))}
      <Count n={items.length} max={max} what="roles" />
      <Button size="sm" variant="tertiary" disabled={items.length >= max} onClick={() => set([...items, { title: "", url: "" }])}>
        <Plus className="size-4" aria-hidden /> Add a role
      </Button>
    </>
  );
}

export function LinksEditor({ items, set, limits, saved }: { items: Draft["links"]; set: (l: Draft["links"]) => void; limits: L; saved: Content["links"] }) {
  const max = num(limits, "links", "max");
  const known = new Set(saved.map((l) => l.url));
  return (
    <>
      {items.map((l, n) => {
        const kept = known.has(l.url.trim());
        return (
          <div key={n} className="space-y-2 rounded-xl border border-line p-3">
            <div className="flex items-start gap-2">
              <div className="min-w-0 flex-1">
                {kept ? (
                  <LimitedText single label="Name" value={l.label} max={60} onChange={(v) => set(items.map((x, i) => (i === n ? { ...x, label: v } : x)))} />
                ) : (
                  <LinkField label="Address (https)" value={l.url} onChange={(v) => set(items.map((x, i) => (i === n ? { ...x, url: v } : x)))} />
                )}
              </div>
              <ItemTools n={n} count={items.length} name={`link ${n + 1}`} onMove={(to) => set(move(items, n, to))} onRemove={() => set(items.filter((_, i) => i !== n))} />
            </div>
            {kept && <p className="truncate font-mono text-small text-muted">{l.url}</p>}
            <LimitedText single label="What is there (optional)" value={l.detail} max={num(limits, "links", "detail")} onChange={(v) => set(items.map((x, i) => (i === n ? { ...x, detail: v } : x)))} />
          </div>
        );
      })}
      <Count n={items.length} max={max} what="links" />
      <Button size="sm" variant="tertiary" disabled={items.length >= max} onClick={() => set([...items, { label: "", url: "", detail: "" }])}>
        <Plus className="size-4" aria-hidden /> Add a link
      </Button>
    </>
  );
}

/** The facts code built from the profile and GitHub: each can be left off the page (facts_hidden). */
export function FactsEditor({ facts, hidden, set }: { facts: Content["facts"]; hidden: string[]; set: (h: string[]) => void }) {
  return (
    <ul className="divide-y divide-line rounded-xl border border-line">
      {facts.map((f) => {
        const off = hidden.includes(f.key);
        return (
          <li key={f.key} className="flex items-center gap-3 px-3 py-2">
            <span className={cx("min-w-0 flex-1 text-body", off ? "text-muted line-through" : "text-ink")}>{f.text}</span>
            <span className="text-small text-muted">{off ? "Hidden" : "Shown"}</span>
            <EyeToggle shown={!off} name={f.text} onToggle={() => set(off ? hidden.filter((k) => k !== f.key) : [...hidden, f.key])} />
          </li>
        );
      })}
    </ul>
  );
}

export function EyeToggle({ shown, name, onToggle }: { shown: boolean; name: string; onToggle: () => void }) {
  const Icon = shown ? Eye : EyeOff;
  return (
    <Tooltip text={shown ? `Hide ${name}` : `Show ${name}`}><button type="button" aria-pressed={!shown} aria-label={shown ? `Hide ${name}` : `Show ${name}`} onClick={onToggle} className="inline-flex size-10 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-surface-2 hover:text-ink disabled:cursor-not-allowed disabled:opacity-50">
      <Icon className="size-4.5" aria-hidden />
    </button></Tooltip>
  );
}
