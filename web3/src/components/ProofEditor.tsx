/**
 * "Edit this page": a job seeker changes every part of the proof page of one company, on the page
 * itself, with the result beside it (a tab on a phone). Nothing is saved until Save, which sends
 * only the parts that changed. The server decides what is acceptable and names the field; the
 * limits come with the page.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Plus, X } from "lucide-react";
import { createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { ApiProblem, client, ok, type Schemas } from "../api/client";
import { cx } from "../lib/cx";
import { Dialog } from "../ui/compat";
import { Button, Callout, Checkbox, Chip, Input, Problem, Skeleton, Textarea } from "../ui/core";
import { Tabs, useFocusTrap, useToast } from "../ui/overlay";
import { ASK_DEFAULT, Figures, headOf, hostOf, kindOf, LinkList, Noticed, openAt, Paper, plan, ProofSheet, RecordRows, Roles, Tech, WorkRow, type Content, type Work } from "./ProofSheet";

type Page = Schemas["ProofPageOut"];
type Item = Schemas["ReviewItemOut"];
type Body = Schemas["ProofPageEditIn"];
type Pair = { value: string; label: string };
type Limits = {
  noticed: number;
  looking_for: number;
  ask: number;
  figures: { max: number; value: number; label: number };
  done: { max: number; title: number; text: number; match: number; metric: { value: number; label: number }; how: { problem: number; did: number; tradeoff: number } };
  shared_tech: { max: number; name: number };
  record: { unit: number; items: number; label: number; value: number };
  open_roles: { max: number; title: number };
  links: { max: number; detail: number };
};

// ------------------------------------------------------------------ what the person is changing

const PARTS = ["looking_for", "figures", "noticed", "done", "shared_tech", "record", "open_roles", "ask", "links", "facts_hidden"] as const;
type Part = (typeof PARTS)[number];
type Draft = {
  noticed: string;
  looking_for: string;
  ask: string;
  done: Work[];
  figures: Pair[];
  shared_tech: string[];
  record: Content["record"];
  open_roles: NonNullable<Content["open_roles"]>;
  links: Content["links"];
  facts_hidden: string[];
};

const draftOf = (c: Content): Draft => ({
  noticed: c.noticed,
  looking_for: c.looking_for ?? "",
  ask: c.ask ?? "",
  done: c.done,
  figures: c.figures ?? [],
  shared_tech: c.shared_tech ?? [],
  record: c.record ?? null,
  open_roles: c.open_roles ?? [],
  links: c.links,
  facts_hidden: c.facts_hidden,
});
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const full = (p?: Pair | null): p is Pair => Boolean(p?.value.trim() && p.label.trim());
const half = (p?: Pair | null) => Boolean(p) && !full(p) && Boolean(p!.value.trim() || p!.label.trim());

/** The page as it would be with these changes; a row that is not finished is not on it yet. */
function applied(base: Content, d: Draft, touched: Part[]): Content {
  const record = d.record && { ...d.record, items: d.record.items.filter(full) };
  return {
    ...base,
    ...d,
    done: d.done.map((w) => ({ ...w, metric: full(w.metric) ? w.metric : null, source: /^https?:\/\//.test(w.source?.url ?? "") ? w.source : null, source_kind: kindOf(w.source?.url) })),
    figures: d.figures.filter(full),
    shared_tech: d.shared_tech.filter((t) => t.trim()),
    record: record && record.unit.trim() && record.items.length ? { ...record, source: record.source?.url ? record.source : null } : null,
    open_roles: d.open_roles.filter((r) => r.title.trim() && r.url.trim()),
    links: d.links.filter((l) => l.url.trim()),
    noticed_sources: d.noticed === base.noticed ? base.noticed_sources : [],
    edited: [...new Set([...(base.edited ?? []), ...touched])],
  };
}

/** Only the changed parts, whole, as the server wants them. */
function bodyOf(d: Draft, touched: Part[]): Body {
  const link = (l?: { label: string; url: string } | null) => (l?.url.trim() ? { label: l.label, url: l.url.trim() } : null);
  const all: Required<Pick<Body, Part>> = {
    noticed: d.noticed,
    looking_for: d.looking_for,
    ask: d.ask,
    done: d.done.map((w) => ({ title: w.title, text: w.text, match: w.match ?? "", metric: w.metric ?? null, how: w.how ?? null, source: link(w.source) })),
    figures: d.figures,
    shared_tech: d.shared_tech,
    record: d.record ? { unit: d.record.unit, items: d.record.items, source: link(d.record.source) } : null,
    open_roles: d.open_roles.map((r) => ({ title: r.title, url: r.url.trim() })),
    links: d.links.map((l) => ({ label: l.label, url: l.url.trim(), detail: l.detail ?? "" })),
    facts_hidden: d.facts_hidden,
  };
  return Object.fromEntries(touched.map((p) => [p, all[p]]));
}

/** Rows with nothing in them leave when their part is closed (all but `open`) or saved. */
function pruned(d: Draft, open?: string | null): Draft {
  const some = (...texts: (string | undefined)[]) => texts.some((t) => t?.trim());
  const r = d.record;
  const next = {
    figures: d.figures.filter((f) => some(f.value, f.label)),
    shared_tech: d.shared_tech.filter((t) => some(t)),
    open_roles: d.open_roles.filter((x) => some(x.title, x.url)),
    links: d.links.filter((l) => some(l.url, l.detail)),
    record: r && some(r.unit, r.source?.url, ...r.items.flatMap((i) => [i.value, i.label])) ? { ...r, items: r.items.filter((i) => some(i.value, i.label)) } : null,
  };
  return { ...d, ...next, ...(open && open in next ? { [open]: d[open as keyof typeof next] } : {}) };
}

/** A number without its words, or the other way round: the server would drop it without a word. */
function unfinished(d: Draft): Record<string, string> {
  const found: Record<string, string> = {};
  const check = (p: Pair | null | undefined, field: string) => {
    if (half(p)) found[`${field}.${p!.value.trim() ? "label" : "value"}`] = p!.value.trim() ? "Say what the number counts." : "Add the number.";
  };
  d.figures.forEach((f, n) => check(f, `figures[${n}]`));
  d.done.forEach((w, n) => check(w.metric, `done[${n}].metric`));
  d.record?.items.forEach((i, n) => check(i, `record.items[${n}]`));
  if (d.record && !d.record.unit.trim() && d.record.items.some(full)) found["record.unit"] = "Say what is counted.";
  if (d.record?.unit.trim() && !d.record.items.some(full)) found["record.items[0].label"] = "Add a project and its number.";
  return found;
}

/** Is this refusal shown beside an input of its own when its part is open? */
const hasField = (field: string) => /[.[]/.test(field) || ["noticed", "looking_for", "ask"].includes(field);
const rootOf = (field: string) => field.split(/[.[]/)[0]!;
/** The place on the page a field belongs to: one piece of work, or a part. */
const placeOf = (field: string) => field.replace(/^done\[(\d+)\].*/, "done-$1").split(/[.[]/)[0]!;

// ------------------------------------------------------------------ the sheet it all stands in

/** A full-height sheet: full screen on a phone, with a margin above. */
export function FullSheet({ title, subtitle, children, footer, onClose, closable = true }: { title: string; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode; onClose: () => void; /** False while a question stands over it, which takes Escape. */ closable?: boolean }) {
  const ref = useFocusTrap<HTMLDivElement>();
  const id = useId();
  useEffect(() => {
    if (!closable) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [closable, onClose]);
  return createPortal(
    <div className="fixed inset-0 z-50 sm:p-4">
      <div className="absolute inset-0 animate-fade bg-[var(--scrim)]" onClick={onClose} aria-hidden />
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1} className="relative flex h-full w-full flex-col overflow-hidden border-line bg-surface shadow-3 outline-none sm:rounded-2xl sm:border">
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-line px-4 py-3 sm:px-6">
          <div className="min-w-0">
            <h2 id={id} className="text-heading font-semibold text-ink">
              {title}
            </h2>
            {subtitle && <p className="text-small text-muted">{subtitle}</p>}
          </div>
          <button type="button" data-close onClick={onClose} aria-label="Close" className="press -mr-2 flex shrink-0 items-center justify-center rounded-lg p-1.5 text-muted hover:bg-surface-2 hover:text-ink">
            <X className="size-5" />
          </button>
        </div>
        {children}
        {footer}
      </div>
    </div>,
    document.body,
  );
}

// ------------------------------------------------------------------ fields

type Notes = { errors: Record<string, string>; warned: Set<string>; kept: Set<string>; busy: boolean };
const NotesContext = createContext<Notes>({ errors: {}, warned: new Set(), kept: new Set(), busy: false });
export const WARNING = "Your profile does not say this. Keep it only if it is true.";

/** One labelled field. How many characters are left is said only when few are. */
function Text({ name, label, value, limit, onChange, rows, hint, https }: { name: string; label: string; value: string; limit?: number; onChange: (value: string) => void; rows?: number; hint?: string; https?: boolean }) {
  const { errors, warned, kept, busy } = useContext(NotesContext);
  const id = useId();
  const error = errors[name];
  const left = (limit ?? Infinity) - [...value.replace(/\s+/g, " ").trim()].length;
  const near = limit !== undefined && !kept.has(value) && left <= Math.max(2, Math.round(limit * 0.15));
  const notes = [error && `${id}-error`, near && `${id}-left`, hint && `${id}-hint`, warned.has(name) && `${id}-warning`].filter(Boolean).join(" ");
  const props = { id, value, disabled: busy, "data-field": name, "aria-invalid": Boolean(error) || (near && left < 0) || undefined, "aria-describedby": notes || undefined, className: cx((error || (near && left < 0)) && "!border-error") };
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="mb-1 block text-small font-semibold text-ink-2">
        {label}
      </label>
      {rows ? <Textarea {...props} rows={rows} maxLength={900} className={cx(props.className, "[field-sizing:content]")} onChange={(e) => onChange(e.target.value)} /> : <Input {...props} maxLength={https ? 900 : 400} {...(https && { type: "url", inputMode: "url" as const, placeholder: "https://", spellCheck: false, autoComplete: "off" })} onChange={(e) => onChange(e.target.value)} />}
      {near && (
        <p id={`${id}-left`} className={cx("tnum mt-1 text-small", left < 0 ? "font-semibold text-error" : "text-muted")}>
          {left < 0 ? `${-left} too many` : `${left} left`}
        </p>
      )}
      {hint && (
        <p id={`${id}-hint`} className="mt-1 text-small text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="mt-1 text-small font-medium text-error">
          {error}
        </p>
      )}
      {warned.has(name) && (
        <p id={`${id}-warning`} className="mt-1 text-small font-medium text-attention">
          {WARNING}
        </p>
      )}
    </div>
  );
}

const iconButton = "press inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-surface-3 hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent";

type Moves = { id: string; what: string; at: number; of: number; least?: number; onMove: (to: number) => void; onRemove: () => void };
function MoveAndRemove({ id, what, at, of, least = 0, onMove, onRemove }: Moves) {
  const { busy } = useContext(NotesContext);
  return (
    <>
      {of > 1 && (
        <>
          <button type="button" className={iconButton} data-move={`${id}-${at}-up`} aria-label={`Move ${what} up`} title="Move up" disabled={busy || at === 0} onClick={() => onMove(at - 1)}>
            <ArrowUp className="size-4" aria-hidden />
          </button>
          <button type="button" className={iconButton} data-move={`${id}-${at}-down`} aria-label={`Move ${what} down`} title="Move down" disabled={busy || at === of - 1} onClick={() => onMove(at + 1)}>
            <ArrowDown className="size-4" aria-hidden />
          </button>
        </>
      )}
      {of > least && (
        <Button variant="ghost" size="sm" className="!px-2" aria-label={`Remove ${what}`} disabled={busy} onClick={onRemove}>
          Remove
        </Button>
      )}
    </>
  );
}

const AddButton = ({ id, children, onClick, expanded }: { id: string; children: ReactNode; onClick: () => void; expanded?: boolean }) => {
  const { busy } = useContext(NotesContext);
  return (
    <button type="button" data-add={id} aria-expanded={expanded} disabled={busy} onClick={onClick} className="press inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-body font-semibold text-primary hover:bg-primary-soft">
      <Plus className="size-4" aria-hidden /> {children}
    </button>
  );
};

// ------------------------------------------------------------------ the editor

function Fold({ title, start, force, children }: { title: string; start: boolean; force: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(start);
  return (
    <details open={open || force} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="cursor-pointer text-small font-semibold text-ink-2">{title}</summary>
      <div className="mt-2 space-y-3">{children}</div>
    </details>
  );
}

type Said = { text: string; undo?: Draft };

export function ProofEditor({ companyId, page: first, onClose }: { companyId: string; page: Page; onClose: () => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const path = { params: { path: { company_id: companyId } } };
  const [page, setPage] = useState(first);
  const [draft, setDraft] = useState(() => draftOf(first.content));
  const [open, setOpen] = useState<string | null>(null);
  const [adding, setAdding] = useState(false); // choosing where a new piece of work comes from
  const [view, setView] = useState<"edit" | "preview">("edit");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [warned, setWarned] = useState<string[]>([]);
  const [said, setSaid] = useState<Said>({ text: "" });
  const [asking, setAsking] = useState<"close" | "restore" | null>(null);
  const [wide, setWide] = useState(() => window.matchMedia("(min-width: 64rem)").matches);
  const left = useRef<HTMLDivElement>(null);
  const right = useRef<HTMLDivElement>(null);
  const focus = useRef<string[]>([]); // where the keyboard goes after the next change, best first

  const company = page.content.company;
  const limits = page.limits as unknown as Limits;
  const start = draftOf(page.content);
  const emptiedAsk = (d: Draft) => !d.ask && askGone; // an old page has no ask, and shows a plain one
  const [askGone, setAskGone] = useState(false);
  const touched = PARTS.filter((p) => !same(draft[p], start[p]) || (p === "ask" && emptiedAsk(draft) && !page.content.edited?.includes("ask")));
  const dirty = touched.length > 0;
  const content = applied(page.content, draft, touched);
  const shownPlan = plan(content);
  const mine = (part: Part) => (page.content.edited ?? []).includes(part) || touched.includes(part);

  useEffect(() => {
    const media = window.matchMedia("(min-width: 64rem)");
    const change = () => setWide(media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  useEffect(() => {
    if (!dirty) return;
    const ask = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [dirty]);
  useLayoutEffect(() => {
    if (!focus.current.length) return;
    for (const selector of focus.current) {
      const found = left.current?.querySelector<HTMLElement>(selector);
      if (found && !found.matches(":disabled")) {
        found.focus();
        if (selector.startsWith("[data-field")) found.parentElement?.scrollIntoView({ block: "center" }); // with what is said under it
        break;
      }
    }
    focus.current = [];
  });
  // The part being edited comes to the top, and the preview follows it.
  useEffect(() => {
    if (!open) return;
    left.current?.querySelector(`[data-place="${open}"]`)?.scrollIntoView({ block: "start" });
    right.current?.querySelector(`[data-part="${open === "figures" ? "top" : open}"]`)?.scrollIntoView({ block: "start" });
    document.activeElement?.closest("[data-field]")?.parentElement?.scrollIntoView({ block: "nearest" });
  }, [open]);

  const change = (part: Partial<Draft>, note: Said = { text: "" }) => {
    const roots = Object.keys(part);
    setDraft((d) => ({ ...d, ...part }));
    setErrors((all) => Object.fromEntries(Object.entries(all).filter(([f]) => !roots.includes(rootOf(f)))));
    setWarned((all) => all.filter((f) => !roots.includes(rootOf(f))));
    setSaid(note);
  };
  const show = (place: string | null, ...at: string[]) => {
    focus.current = at.length ? at : place ? [`[data-place="${place}"] :is(input,textarea)`] : [];
    setOpen(place);
    setDraft((d) => pruned(d, place));
    if (place) setAdding(false);
  };
  const done = (place: string) => show(null, `[data-edit="${place}"]`, `[data-add="${place}"]`);
  const removed = (what: string, part: Partial<Draft>, ...at: string[]) => {
    const undo = draft;
    focus.current = at;
    change(part, { text: `${what} removed.`, undo });
  };

  const keep = (fresh: Page) => {
    queryClient.setQueryData(["proof-page", companyId], fresh);
    queryClient.setQueryData<Item[]>(["review"], (all) => all?.map((x) => (x.company.id === companyId && x.proof_page ? { ...x, proof_page: fresh } : x)));
    for (const key of ["review", "timeline"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };
  const load = (fresh: Page) => {
    setPage(fresh);
    setDraft(draftOf(fresh.content));
    setAskGone(false);
    setErrors({});
    setWarned([]);
    setAdding(false);
  };
  const refused = (found: Record<string, string>) => {
    setErrors(found);
    const field = Object.keys(found)[0];
    if (!field) return;
    setView("edit");
    show(placeOf(field), `[data-field="${CSS.escape(field)}"]`, `[data-edit="${placeOf(field)}"]`);
  };
  const save = useMutation({
    mutationFn: (d: Draft) => ok(client.PUT("/api/companies/{company_id}/proof-page", { ...path, body: { ...bodyOf(d, touched), row_version: page.row_version } })),
    onSuccess: (fresh) => {
      keep(fresh);
      const warnings = fresh.warnings ?? [];
      if (!warnings.length) {
        toast({ tone: "good", title: fresh.live ? "Saved. The public page is updated." : "Page saved." });
        return onClose();
      }
      load(fresh); // stays open: what the profile does not say is marked beside its part
      setWarned(warnings.map((w) => w.field));
      setView("edit");
      show(null, `[data-edit="${placeOf(warnings[0]!.field)}"]`);
      setSaid({ text: "Saved. Read the marked part." });
    },
    onError: (error) => error instanceof ApiProblem && error.status === 422 && error.field && refused({ [error.field]: error.message }),
  });
  const reload = useMutation({
    mutationFn: () => ok(client.GET("/api/companies/{company_id}/proof-page", path)),
    onSuccess: (fresh) => {
      keep(fresh);
      const theirs = draftOf(fresh.content);
      setDraft({ ...theirs, ...Object.fromEntries(touched.map((p) => [p, draft[p]])) });
      setPage(fresh);
      setErrors({});
      save.reset();
      setSaid({ text: "Loaded. What you changed here is kept. Save to use it." });
    },
  });
  const restore = useMutation({
    mutationFn: () => ok(client.PUT("/api/companies/{company_id}/proof-page", { ...path, body: { restore: true, row_version: page.row_version } })),
    onSuccess: (fresh) => {
      keep(fresh);
      load(fresh);
      setOpen(null);
      setAsking(null);
      setSaid({ text: "The engine's version is back." });
    },
  });
  const conflict = [save.error, restore.error].some((e) => e instanceof ApiProblem && e.code === "version_conflict");
  const busy = save.isPending || reload.isPending || restore.isPending;
  const close = () => {
    if (busy) return;
    if (dirty) setAsking("close");
    else onClose();
  };
  const onSave = () => {
    const ready = pruned(draft);
    setDraft(ready);
    const found = unfinished(ready);
    if (Object.keys(found).length) return refused(found);
    setSaid({ text: "" });
    save.mutate(ready);
  };
  // What was typed is only marked wrong by the server beside its field; anything else is said below.
  const elsewhere = save.error && !conflict && !(save.error instanceof ApiProblem && save.error.field && errors[save.error.field]);

  // ---------------------------------------------------------------- one part on the page

  /** A part as the page shows it, with its buttons; or its fields; or a way to add it. */
  const box = (o: { place: string; part: Part; title: string; has: boolean; view: ReactNode; form: ReactNode; add: string; onAdd?: () => void; onEdit?: () => void; onRemove?: () => void; tools?: ReactNode; yours?: boolean }) => {
    if (!o.has && open !== o.place)
      return (
        <div key={o.place} className="px-2">
          <AddButton id={o.place} onClick={() => (o.onAdd?.(), show(o.place))}>
            {o.add}
          </AddButton>
        </div>
      );
    const editing = open === o.place;
    const here = Object.entries(errors).filter(([f]) => placeOf(f) === o.place);
    return (
      <section key={o.place} data-place={o.place} aria-label={o.title} className={cx("scroll-mt-3 rounded-xl border", editing ? "border-primary-line bg-surface" : "border-line bg-bg")}>
        <div className="flex min-h-11 flex-wrap items-center gap-x-1 px-3 py-1">
          <h3 className="mr-auto flex min-w-0 items-center gap-2 text-small font-semibold text-ink-2">
            <span className="truncate">{o.title}</span>
            {(o.yours ?? mine(o.part)) && <Chip tone="primary" title="You changed this. The engine will not write over it.">Yours</Chip>}
          </h3>
          {o.tools}
          {o.onRemove && (
            <Button variant="ghost" size="sm" className="!px-2" aria-label={`Remove ${o.title}`} disabled={busy} onClick={o.onRemove}>
              Remove
            </Button>
          )}
          <Button variant={editing ? "soft" : "secondary"} size="sm" data-edit={o.place} aria-expanded={editing} aria-label={`${editing ? "Done with" : "Edit"} ${o.title}`} disabled={busy} onClick={() => (editing ? done(o.place) : (o.onEdit?.(), show(o.place)))}>
            {editing ? "Done" : "Edit"}
          </Button>
        </div>
        {editing ? (
          <div className="space-y-3 border-t border-line p-3">{o.form}</div>
        ) : (
          <Paper className="rounded-b-xl">
            <div className="px-3 pt-1 pb-3">{o.view}</div>
          </Paper>
        )}
        {here
          .filter(([f]) => !editing || !hasField(f))
          .map(([f, text]) => (
            <p key={f} className="px-3 pb-2 text-small font-medium text-error">
              {text}
            </p>
          ))}
        {!editing && warned.some((f) => placeOf(f) === o.place) && (
          <p className="border-t border-line px-3 py-2 text-small font-medium text-attention">{WARNING}</p>
        )}
      </section>
    );
  };

  /** A list's rows, each with its fields, and "Add" until the limit. */
  function rows<T>(o: { part: "figures" | "shared_tech" | "open_roles" | "links" | "record"; items: T[]; max: number; what: string; add: string; blank: T; put: (items: T[]) => void; row: (item: T, set: (item: T) => void, n: number) => ReactNode }) {
    const id = `row-${o.part}`;
    return (
      <>
        <ul className="space-y-3">
          {o.items.map((item, n) => (
            <li key={n} data-row={`${id}-${n}`} className="rounded-lg border border-line bg-surface-2 p-2.5">
              <div className="mb-1 flex items-center gap-1">
                <span className="mr-auto text-small text-muted">
                  {o.what[0]!.toUpperCase() + o.what.slice(1)} {n + 1}
                </span>
                <MoveAndRemove
                  id={id}
                  what={`${o.what} ${n + 1}`}
                  at={n}
                  of={o.items.length}
                  onMove={(to) => {
                    focus.current = moved(id, n, to);
                    o.put(swap(o.items, n, to));
                    setSaid({ text: `Moved to ${to + 1} of ${o.items.length}.` });
                  }}
                  onRemove={() => {
                    const undo = draft;
                    focus.current = [`[data-add="${id}"]`];
                    o.put(o.items.filter((_, i) => i !== n));
                    setSaid({ text: `${o.what[0]!.toUpperCase() + o.what.slice(1)} ${n + 1} removed.`, undo });
                  }}
                />
              </div>
              {o.row(item, (next) => o.put(o.items.map((x, i) => (i === n ? next : x))), n)}
            </li>
          ))}
        </ul>
        {o.items.length < o.max ? (
          <AddButton
            id={id}
            onClick={() => {
              focus.current = [`[data-row="${id}-${o.items.length}"] input`];
              o.put([...o.items, o.blank]);
            }}
          >
            {o.add}
          </AddButton>
        ) : (
          <p data-add={id} tabIndex={-1} className="text-small text-muted">{o.max} is the most.</p>
        )}
      </>
    );
  }

  const pair = (field: string, p: Pair, set: (p: Pair) => void, limit: { value: number; label: number }, what: string) => (
    <div className="grid grid-cols-[6rem_minmax(0,1fr)] gap-2">
      <Text name={`${field}.value`} label="Number" value={p.value} limit={limit.value} onChange={(value) => set({ ...p, value })} />
      <Text name={`${field}.label`} label={what} value={p.label} limit={limit.label} onChange={(label) => set({ ...p, label })} />
    </div>
  );

  const putWork = (n: number, part: Partial<Work>) => change({ done: draft.done.map((w, i) => (i === n ? { ...w, ...part } : w)) });
  const work = (w: Work, n: number) => {
    const field = `done[${n}]`;
    const title = w.title || `work ${n + 1}`;
    const how = { problem: "", did: "", tradeoff: "", ...w.how };
    const putHow = (part: Partial<typeof how>) => {
      const next = { ...how, ...part };
      putWork(n, { how: next.problem || next.did || next.tradeoff ? next : null });
    };
    return box({
      place: `done-${n}`,
      part: "done",
      title: `Work ${n + 1}`,
      has: true,
      yours: Boolean(page.content.edited?.includes("done")) || !start.done.some((was) => same(was, w)),
      add: "",
      tools: (
        <MoveAndRemove
          id="done"
          what={title}
          at={n}
          of={draft.done.length}
          least={1}
          onMove={(to) => {
            focus.current = moved("done", n, to);
            change({ done: swap(draft.done, n, to) }, { text: `Moved to ${to + 1} of ${draft.done.length}.` });
            if (open === `done-${n}`) setOpen(`done-${to}`);
            else if (open === `done-${to}`) setOpen(`done-${n}`);
          }}
          onRemove={() => {
            if (open?.startsWith("done-")) setOpen(null);
            removed(`Work ${n + 1}`, { done: draft.done.filter((_, i) => i !== n) }, '[data-add="done"]');
          }}
        />
      ),
      view: <WorkRow work={content.done[n]!} head={headOf(company)} />,
      form: (
        <>
          <Text name={`${field}.title`} label="Title" value={w.title} limit={limits.done.title} onChange={(title) => putWork(n, { title })} />
          <Text name={`${field}.text`} label="What you did" rows={3} value={w.text} limit={limits.done.text} onChange={(text) => putWork(n, { text })} />
          <Text name={`${field}.match`} label={`What ${company.length <= 28 ? company : "the company"} is building that it fits (optional)`} value={w.match ?? ""} limit={limits.done.match} onChange={(match) => putWork(n, { match })} />
          {pair(`${field}.metric`, w.metric ?? { value: "", label: "" }, (p) => putWork(n, { metric: p.value || p.label ? p : null }), limits.done.metric, "What it counts (optional)")}
          <Text name={`${field}.source.url`} label="Link to it (optional)" https value={w.source?.url ?? ""} onChange={(url) => putWork(n, { source: linkFor(page.content, url) })} />
          <Fold title="How it was built (optional)" start={Boolean(w.how)} force={Object.keys(errors).some((f) => f.startsWith(`${field}.how`))}>
              <Text name={`${field}.how.problem`} label="The problem" rows={2} value={how.problem} limit={limits.done.how.problem} onChange={(problem) => putHow({ problem })} />
              <Text name={`${field}.how.did`} label="What I did" rows={3} value={how.did} limit={limits.done.how.did} onChange={(did) => putHow({ did })} />
              <Text name={`${field}.how.tradeoff`} label="The trade-off" rows={2} value={how.tradeoff} limit={limits.done.how.tradeoff} onChange={(tradeoff) => putHow({ tradeoff })} />
          </Fold>
        </>
      ),
    });
  };
  const addWork = (title = "", text = "") => {
    const n = draft.done.length;
    change({ done: [...draft.done, { title, text, match: "", metric: null, how: null, source: null, source_kind: "none" }] });
    show(`done-${n}`);
  };

  const facts = page.content.facts.filter((f) => {
    // A fact the page never prints (said by a link's detail, a figure or the role line) is no choice.
    const p = plan({ ...content, facts: [f], facts_hidden: [] });
    return p.yearsFigure || p.notes.length > 0 || p.github;
  });

  const edit = (
    <div className="space-y-2.5">
      <Paper className="rounded-xl border border-line">
        <div className="p-3">
          <p className="for">
            Written for <b>{company}</b>
          </p>
          <p className="n1">{content.person}</p>
          {shownPlan.role && <p className="role">{shownPlan.role}</p>}
        </div>
      </Paper>
      {box({
        place: "looking_for",
        part: "looking_for",
        title: "Looking for",
        has: Boolean(draft.looking_for),
        add: "Add what you are looking for",
        onRemove: () => (setOpen(null), removed("Looking for", { looking_for: "" }, '[data-add="looking_for"]')),
        view: (
          <p className="want">
            <b>Looking for:</b> {draft.looking_for}
          </p>
        ),
        form: <Text name="looking_for" label="Looking for" value={draft.looking_for} limit={limits.looking_for} onChange={(looking_for) => change({ looking_for })} />,
      })}
      {box({
        place: "figures",
        part: "figures",
        title: "Key numbers",
        has: draft.figures.length > 0 || shownPlan.yearsFigure,
        add: "Add a key number",
        onAdd: () => change({ figures: [{ value: "", label: "" }] }),
        onEdit: () => shownPlan.yearsFigure && change({ figures: shownPlan.figures }),
        onRemove: () => (setOpen(null), removed("Key numbers", shownPlan.yearsFigure ? { facts_hidden: [...draft.facts_hidden, "years"] } : { figures: [] }, '[data-add="figures"]')),
        view: <Figures figures={shownPlan.figures} />,
        form: rows({ part: "figures", items: draft.figures, max: limits.figures.max, what: "number", add: "Add a number", blank: { value: "", label: "" }, put: (figures) => change({ figures }), row: (f, set, n) => pair(`figures[${n}]`, f, set, limits.figures, "What it counts") }),
      })}
      {box({
        place: "noticed",
        part: "noticed",
        title: "What I noticed",
        has: true,
        add: "",
        view: <Noticed content={content} />,
        form: <Text name="noticed" label={`What you noticed about ${company}`} rows={4} value={draft.noticed} limit={limits.noticed} hint={(page.content.noticed_sources ?? []).length ? "New words take the “Read at” links off: they were for the old ones." : undefined} onChange={(noticed) => change({ noticed })} />,
      })}
      {draft.done.map(work)}
      <div className="px-2">
        {draft.done.length < limits.done.max ? (
          <AddButton id="done" expanded={adding} onClick={() => (setOpen(null), setAdding(!adding), (focus.current = adding ? [] : ["[data-choose]"]))}>
            Add a piece of work
          </AddButton>
        ) : (
          <p data-add="done" tabIndex={-1} className="text-small text-muted">{limits.done.max} pieces of work is the most.</p>
        )}
        {errors.done && <p className="text-small font-medium text-error">{errors.done}</p>}
      </div>
      {adding && <Choose companyId={companyId} has={draft.done.map((w) => w.title)} onPick={addWork} />}
      {box({
        place: "shared_tech",
        part: "shared_tech",
        title: "On both sides",
        has: draft.shared_tech.length > 0,
        add: "Add technology you share",
        onAdd: () => change({ shared_tech: [""] }),
        onRemove: () => (setOpen(null), removed("On both sides", { shared_tech: [] }, '[data-add="shared_tech"]')),
        view: <Tech names={content.shared_tech ?? []} />,
        form: rows({ part: "shared_tech", items: draft.shared_tech, max: limits.shared_tech.max, what: "technology", add: "Add a technology", blank: "", put: (shared_tech) => change({ shared_tech }), row: (t, set, n) => <Text name={`shared_tech[${n}]`} label="Name" value={t} limit={limits.shared_tech.name} onChange={set} /> }),
      })}
      {box({
        place: "record",
        part: "record",
        title: "Public record",
        has: Boolean(draft.record),
        add: "Add a public record",
        onAdd: () => change({ record: { unit: "", items: [{ label: "", value: "" }], source: null } }),
        onRemove: () => (setOpen(null), removed("Public record", { record: null }, '[data-add="record"]')),
        view: content.record ? <RecordRows record={content.record} /> : <p className="note">Not finished.</p>,
        form: draft.record && (
          <>
            <Text name="record.unit" label="What is counted" hint="For example: Merged pull requests" value={draft.record.unit} limit={limits.record.unit} onChange={(unit) => change({ record: { ...draft.record!, unit } })} />
            {rows({ part: "record", items: draft.record.items, max: limits.record.items, what: "project", add: "Add a project", blank: { label: "", value: "" }, put: (items) => change({ record: { ...draft.record!, items } }), row: (i, set, n) => pair(`record.items[${n}]`, i, set, limits.record, "Project") })}
            <Text name="record.source.url" label="Where it can be checked (optional)" https value={draft.record.source?.url ?? ""} onChange={(url) => change({ record: { ...draft.record!, source: linkFor(page.content, url) } })} />
          </>
        ),
      })}
      {box({
        place: "open_roles",
        part: "open_roles",
        title: "Open roles",
        has: draft.open_roles.length > 0,
        add: "Add an open role",
        onAdd: () => change({ open_roles: [{ title: "", url: "" }] }),
        onRemove: () => (setOpen(null), removed("Open roles", { open_roles: [] }, '[data-add="open_roles"]')),
        view: (
          <dl className="ask">
            <div>
              <dt>{openAt(company)}</dt>
              <dd>{content.open_roles?.length ? <Roles roles={content.open_roles} /> : "Not finished."}</dd>
            </div>
          </dl>
        ),
        form: rows({
          part: "open_roles",
          items: draft.open_roles,
          max: limits.open_roles.max,
          what: "role",
          add: "Add a role",
          blank: { title: "", url: "" },
          put: (open_roles) => change({ open_roles }),
          row: (r, set, n) => (
            <div className="space-y-2">
              <Text name={`open_roles[${n}].title`} label="Title" value={r.title} limit={limits.open_roles.title} onChange={(title) => set({ ...r, title })} />
              <Text name={`open_roles[${n}].url`} label="Address of the role" https value={r.url} onChange={(url) => set({ ...r, url })} />
            </div>
          ),
        }),
      })}
      {box({
        place: "ask",
        part: "ask",
        title: "Reply",
        has: Boolean(shownPlan.ask),
        add: "Add what you ask for",
        onAdd: () => (setAskGone(false), change({ ask: ASK_DEFAULT })),
        onEdit: () => !draft.ask && change({ ask: ASK_DEFAULT }),
        onRemove: () => (setOpen(null), setAskGone(true), removed("Reply", { ask: "" }, '[data-add="ask"]')),
        view: (
          <dl className="ask">
            <div>
              <dt>Reply</dt>
              <dd>{shownPlan.ask}</dd>
            </div>
          </dl>
        ),
        form: <Text name="ask" label="What you ask for" rows={2} value={draft.ask} limit={limits.ask} onChange={(ask) => (setAskGone(true), change({ ask }))} />,
      })}
      {box({
        place: "links",
        part: "links",
        title: "Links",
        has: draft.links.length > 0,
        add: "Add a link",
        onAdd: () => change({ links: [{ label: "", url: "", detail: "" }] }),
        onRemove: () => (setOpen(null), removed("Links", { links: [] }, '[data-add="links"]')),
        view: content.links.length ? <LinkList links={content.links} /> : <p className="note">Not finished.</p>,
        form: rows({
          part: "links",
          items: draft.links,
          max: limits.links.max,
          what: "link",
          add: "Add a link",
          blank: { label: "", url: "", detail: "" },
          put: (links) => change({ links }),
          row: (l, set, n) => (
            <div className="space-y-2">
              <Text name={`links[${n}].url`} label="Address" https value={l.url} onChange={(url) => set({ ...l, url, label: linkFor(page.content, url)?.label ?? "" })} />
              <Text name={`links[${n}].detail`} label="What is there (optional)" value={l.detail ?? ""} limit={limits.links.detail} onChange={(detail) => set({ ...l, detail })} />
            </div>
          ),
        }),
      })}
      {facts.length > 0 && (
        <fieldset className="rounded-xl border border-line p-3" disabled={busy}>
          <legend className="px-1 text-small font-semibold text-ink-2">Plain facts to show</legend>
          <div className="space-y-1.5">
            {facts.map((f) => (
              <Checkbox key={f.key} label={f.text} checked={!draft.facts_hidden.includes(f.key)} disabled={busy} onChange={(on) => change({ facts_hidden: on ? draft.facts_hidden.filter((k) => k !== f.key) : [...draft.facts_hidden, f.key] })} />
            ))}
          </div>
        </fieldset>
      )}
    </div>
  );

  const notes = { errors, warned: new Set(warned), kept: textsOf(page.content), busy };
  return (
    <NotesContext value={notes}>
      <FullSheet
        title={`Edit your page for ${company}`}
        subtitle={`This changes the page for ${company} only. ${page.state === "published" ? "Changes go live when you save." : page.state === "withdrawn" ? "This page is down; it stays down." : "It is not public yet."}`}
        onClose={close}
        closable={!asking}
        footer={
          <div className="shrink-0 space-y-2 border-t border-line px-4 py-3 sm:px-6">
            {conflict && (
              <Callout tone="attention" title="This page changed in another tab">
                <p role="alert">Nothing was saved. Load the newer page; what you changed here stays.</p>
                <Button variant="secondary" size="sm" className="mt-2" busy={reload.isPending} onClick={() => (restore.reset(), setAsking(null), reload.mutate())}>
                  Load the newer page
                </Button>
              </Callout>
            )}
            <Problem error={reload.error ?? (elsewhere ? save.error : null)} />
            <div className="flex flex-wrap items-center gap-2">
              {page.can_restore && (
                <Button variant="ghost" size="sm" className="!px-2 max-sm:order-last max-sm:w-full" disabled={busy} onClick={() => (restore.reset(), setAsking("restore"))}>
                  Start again from the engine&rsquo;s version
                </Button>
              )}
              <p role="status" className="mr-auto min-w-0 text-small text-muted empty:hidden max-sm:basis-full">
                {save.isPending ? "Saving…" : Object.keys(errors).length ? <span className="font-medium text-error">Not saved. Fix the marked field.</span> : said.text}
                {said.undo && !busy && (
                  <button type="button" className="ml-1.5 font-semibold text-primary underline underline-offset-4" onClick={() => (setDraft(said.undo!), setAskGone(false), setSaid({ text: "Put back." }))}>
                    Undo
                  </button>
                )}
              </p>
              <Button variant="secondary" className="ml-auto" disabled={busy} onClick={close}>
                {dirty ? "Cancel" : "Close"}
              </Button>
              <Button busy={save.isPending} disabled={!dirty || busy || conflict} onClick={onSave}>
                Save
              </Button>
            </div>
          </div>
        }
      >
        {!wide && (
          <div className="shrink-0 px-4">
            <Tabs label="Edit or preview" value={view} onChange={setView} tabs={[{ key: "edit", label: "Edit" }, { key: "preview", label: "Preview" }]} />
          </div>
        )}
        <div className="flex min-h-0 flex-1">
          <div ref={left} hidden={!wide && view !== "edit"} className="min-w-0 flex-1 overflow-y-auto overscroll-contain bg-surface p-3 sm:p-4 lg:max-w-[34rem] lg:border-r lg:border-line">
            <div className="mx-auto max-w-[40rem]">{edit}</div>
          </div>
          <div ref={right} hidden={!wide && view !== "preview"} tabIndex={0} role="group" aria-label="Preview" className="min-w-0 flex-1 overflow-y-auto overscroll-contain bg-bg">
            <ProofSheet content={content} />
          </div>
        </div>
      </FullSheet>
      {asking === "close" && (
        <Dialog
          title="Leave without saving?"
          onClose={() => setAsking(null)}
          footer={
            <>
              <Button variant="secondary" onClick={() => setAsking(null)}>
                Keep editing
              </Button>
              <Button variant="danger" onClick={onClose}>
                Discard changes
              </Button>
            </>
          }
        >
          <p className="text-body">Your changes to this page are not saved.</p>
        </Dialog>
      )}
      {asking === "restore" && (
        <Dialog
          title="Start again?"
          onClose={() => setAsking(null)}
          footer={
            <>
              <Button variant="secondary" onClick={() => setAsking(null)}>
                Keep my version
              </Button>
              <Button variant="danger" busy={restore.isPending} onClick={() => restore.mutate()}>
                Use the engine&rsquo;s version
              </Button>
            </>
          }
        >
          <p className="text-body">
            Everything you changed on this page is replaced by what the engine wrote.{page.live ? " The public page changes at once." : ""}
          </p>
          <Problem error={restore.error} />
        </Dialog>
      )}
    </NotesContext>
  );
}

const swap = <T,>(items: T[], a: number, b: number) => items.map((x, i) => (i === a ? items[b]! : i === b ? items[a]! : x));
/** After a move the keyboard stays on the same button of the same item, or its other one at an end. */
const moved = (id: string, from: number, to: number) => (from > to ? ["up", "down"] : ["down", "up"]).map((way) => `[data-move="${id}-${to}-${way}"]`);

/** The link an address stands for: the page's own, with its name, or the person's. */
function linkFor(c: Content, url: string): Work["source"] {
  if (!url.trim()) return null;
  const known = [...c.links, ...c.done.flatMap((d) => d.source ?? []), ...(c.record?.source ? [c.record.source] : [])].find((l) => l.url === url.trim());
  return known ?? { label: hostOf(url), url, detail: "" };
}

/** Texts the page already had may stay, even an older one longer than today's limit. */
const textsOf = (c: Content) => new Set([c.noticed, ...c.done.flatMap((d) => [d.title, d.text, d.match ?? "", d.how?.problem ?? "", d.how?.did ?? "", d.how?.tradeoff ?? ""])]);

// ------------------------------------------------------------------ a new piece of work

function Choose({ companyId, has, onPick }: { companyId: string; has: string[]; onPick: (title?: string, text?: string) => void }) {
  const query = useQuery({ queryKey: ["proof-choices", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/proof-page/choices", { params: { path: { company_id: companyId } } })) });
  const left = query.data?.achievements.filter((a) => !has.includes(a.title)) ?? [];
  return (
    <section aria-label="Add a piece of work" className="space-y-3 rounded-xl border border-primary-line bg-surface p-3">
      <Button variant="secondary" size="sm" data-choose onClick={() => onPick()}>
        Write your own
      </Button>
      <h3 className="text-small font-semibold text-ink-2">Choose from your achievements</h3>
      {query.isPending ? (
        <Skeleton rows={3} />
      ) : query.isError ? (
        <div className="space-y-2">
          <Problem error={query.error} />
          <Button variant="secondary" size="sm" onClick={() => void query.refetch()}>
            Try again
          </Button>
        </div>
      ) : left.length === 0 ? (
        <p className="text-small text-muted">{query.data.achievements.length ? "All of them are on the page." : "Your profile has no achievements yet."}</p>
      ) : (
        <ul className="space-y-2">
          {left.map((a) => (
            <li key={a.n}>
              <button type="button" onClick={() => onPick(a.title, a.text)} className="press block w-full rounded-lg border border-line-strong bg-surface p-2.5 text-left hover:border-primary hover:bg-primary-soft">
                <span className="block text-body font-semibold text-ink">{a.title}</span>
                {a.text !== a.title && <span className="block text-small text-muted">{a.text}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
