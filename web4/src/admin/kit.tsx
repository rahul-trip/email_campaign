/**
 * Small pieces only the console uses, built from web4's kit: a form dialog, a typed confirmation,
 * a table, a status pill, the kind badge and the loading / error gate every page reads through.
 */
import type { UseQueryResult } from "@tanstack/react-query";
import { AlertCircle, Briefcase, Building2, Check, ChevronDown, ChevronUp, ChevronsUpDown } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ApiProblem, type Schemas } from "../api/client";
import { useMe } from "../app/session";
import { cx } from "../lib/cx";
import { DICTIONARY, modeOf } from "../mode/dictionary";
import { Block, Button, ErrorState } from "../ui/core";
import { Field, Input, Textarea } from "../ui/form";
import { useParam } from "./nav";
import { StatusBadge } from "../ui/badges";

export type Kind = Schemas["WorkspaceKind"];

/** Who is signed in as staff. Plans, AI models, roles and some settings are for a superadmin only. */
export function useStaff() {
  const me = useMe();
  const role = me.data?.user.platform_role ?? null;
  return { me: me.data, role, isSuper: role === "superadmin" };
}

export const READ_ONLY = "Read-only access: only a superadmin can do this";

// ------------------------------------------------------------------ status

type Tone = "good" | "attention" | "error" | "muted";
const TONE_KIND = { good: "pass", attention: "check", error: "fail", muted: "unknown" } as const;

/** A status is an icon and a word: the word is the children. */
export const Pill = ({ tone, children }: { tone: Tone; children: ReactNode }) => <StatusBadge kind={TONE_KIND[tone]} label={children} />;

/** Which kind of workspace: the icon carries the mode's colour, the word stays in ink. */
export function KindBadge({ kind }: { kind?: Kind | null }) {
  const mode = modeOf(kind);
  const Icon = mode === "job" ? Briefcase : Building2;
  return (
    <span className="inline-flex min-h-6 items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2.5 text-label font-semibold whitespace-nowrap text-ink">
      <Icon className="size-3.5" style={{ color: mode === "job" ? "var(--teal)" : "var(--primary)" }} aria-hidden />
      {DICTIONARY[mode].name}
    </span>
  );
}

/** Each plan's colour, from the theme only and never a status colour, so a plan never reads as health. */
const PLAN_COLOURS: Record<string, string> = { free: "var(--stopped-dot)", starter: "var(--working-dot)", pro: "var(--teal)", unlimited: "var(--staff)" };
const SPARE_COLOURS = ["var(--primary)", "var(--working)", "var(--stopped)"];
export function planColour(code?: string | null): string {
  if (!code) return "var(--stopped-dot)";
  if (PLAN_COLOURS[code]) return PLAN_COLOURS[code];
  // A plan staff added later keeps one colour everywhere: chosen from its code.
  const sum = [...code].reduce((n, c) => n + c.charCodeAt(0), 0);
  return SPARE_COLOURS[sum % SPARE_COLOURS.length]!;
}

/** Which plan, as a dot of the plan's colour and its name in ink. */
export function PlanBadge({ code, name }: { code?: string | null; name: ReactNode }) {
  return (
    <span className="inline-flex min-h-6 items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2.5 text-label font-semibold whitespace-nowrap text-ink">
      <span className="size-2 shrink-0 rounded-full" style={{ background: planColour(code) }} aria-hidden />
      {name}
    </span>
  );
}

/** A local date, with the exact UTC time on hover. */
export function When({ iso, time }: { iso?: string | null; time?: boolean }) {
  if (!iso) return <span className="text-muted">Not known</span>;
  const d = new Date(iso);
  return (
    <time dateTime={iso} title={`${d.toISOString().replace("T", " ").slice(0, 16)} UTC`}>
      {time ? d.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}
    </time>
  );
}

// ------------------------------------------------------------------ states

/** The loading skeleton, the error with a retry, or the page. */
export function Gate<T>({ query, rows = 4, children }: { query: UseQueryResult<T>; rows?: number; children: (data: T) => ReactNode }) {
  if (query.isError) return <ErrorState onRetry={() => void query.refetch()} />;
  if (!query.data) {
    return (
      <div className="space-y-3" role="status" aria-label="Loading">
        {Array.from({ length: rows }, (_, i) => (
          <Block key={i} className="h-12 w-full" />
        ))}
      </div>
    );
  }
  return <>{children(query.data)}</>;
}

/** What a refused or failed change says, in the server's words. */
export function Problem({ error, className }: { error: unknown; className?: string }) {
  if (!error) return null;
  // A refusal the server worded for people is shown as it is; a crash or an unknown failure gets a plain line and a reference to quote.
  const text =
    error instanceof ApiProblem
      ? error.status >= 500 || !error.message
        ? `That did not work on our side. Try again; if it keeps happening, tell the team: ${error.code || "error"} (${error.status}) at ${new Date().toISOString().slice(0, 16).replace("T", " ")} UTC.`
        : error.message
      : "That did not work. Check your connection and try again.";
  return (
    <p role="alert" className={cx("flex items-start gap-1.5 text-small text-error", className)}>
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
      {text}
    </p>
  );
}

/** "Saved." after a change went through. */
export const Saved = ({ show, children = "Saved." }: { show: boolean; children?: ReactNode }) =>
  show ? (
    <span role="status" className="inline-flex items-center gap-1 text-small text-good">
      <Check className="size-4" aria-hidden /> {children}
    </span>
  ) : null;

// ------------------------------------------------------------------ layout

/** A figure with its name: the tiles at the top of a page. */
export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "attention" | "error" }) {
  return (
    <div className="card p-4">
      <div className="text-small text-muted">{label}</div>
      <div className={cx("tnum mt-1 text-title font-semibold", tone === "attention" ? "text-attention" : tone === "error" ? "text-error" : "text-ink")}>{value}</div>
      {hint && <div className="mt-0.5 text-small text-muted">{hint}</div>}
    </div>
  );
}

/** A titled card. `fold` makes it a closed disclosure (opened by its title); nothing is hidden from a keyboard. */
export function Section({ title, subtitle, actions, fold, children, className }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; fold?: boolean; children: ReactNode; className?: string }) {
  const [open, setOpen] = useState(!fold);
  const id = useId();
  return (
    <section className={cx("card p-5", className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          {fold ? (
            <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)} className="-ml-1 inline-flex min-h-8 items-center gap-1.5 rounded-lg px-1 text-heading font-semibold text-ink hover:bg-surface-2">
              <ChevronDown className={cx("size-4 transition-transform duration-150", !open && "-rotate-90")} aria-hidden />
              {title}
            </button>
          ) : (
            <h2 className="text-heading font-semibold text-ink">{title}</h2>
          )}
          {subtitle && <p className="mt-0.5 text-small text-muted">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {open && (
        <div id={id} className="mt-4">
          {children}
        </div>
      )}
    </section>
  );
}

/** On a phone (below 640px) each row becomes a card: the heading row is hidden and each cell shows its `label`. */
export const Table = ({ children, className }: { children: ReactNode; className?: string }) => (
  <div className={cx("relative overflow-x-auto rounded-xl border border-line bg-surface max-sm:[&_table]:block max-sm:[&_tbody]:block max-sm:[&_thead]:sr-only max-sm:[&_tr]:block max-sm:[&_tr]:border-b max-sm:[&_tr]:border-line max-sm:[&_tr]:py-2", className)}>
    <table className="w-full text-left text-body">{children}</table>
  </div>
);
export const Th = ({ children, className, sort }: { children?: ReactNode; className?: string; sort?: "ascending" | "descending" | "none" }) => (
  <th scope="col" aria-sort={sort} className={cx("border-b border-line bg-surface-2 px-3 py-2 text-label font-semibold whitespace-nowrap text-muted", className)}>
    {children}
  </th>
);
export const Td = ({ children, className, label }: { children?: ReactNode; className?: string; label?: string }) => (
  <td data-label={label} className={cx("border-b border-line px-3 py-2.5 align-middle max-sm:flex max-sm:items-baseline max-sm:justify-between max-sm:gap-3 max-sm:border-0 max-sm:py-1 max-sm:before:text-label max-sm:before:text-muted max-sm:before:content-[attr(data-label)]", className)}>{children}</td>
);

export type Sort = { key: string; dir: "ascending" | "descending" };

/** The sort held in the address (`?sort=name&dir=desc`) and a function that orders rows by it. */
export function useSort<T>(getters: Record<string, (row: T) => string | number | null | undefined>, initial?: Sort): { sort: Sort | null; toggle: (key: string) => void; apply: (rows: T[]) => T[]; aria: (key: string) => "ascending" | "descending" | "none" } {
  const [key, setKey] = useParam("sort", initial?.key ?? "");
  const [dir, setDir] = useParam("dir", initial?.dir === "descending" ? "desc" : "asc");
  const sort: Sort | null = key && getters[key] ? { key, dir: dir === "desc" ? "descending" : "ascending" } : null;
  const toggle = (k: string) => {
    if (sort?.key === k) setDir(sort.dir === "ascending" ? "desc" : "asc");
    else {
      setKey(k);
      setDir("asc");
    }
  };
  const apply = (rows: T[]) => {
    if (!sort) return rows;
    const get = getters[sort.key]!;
    const sign = sort.dir === "ascending" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = get(a) ?? "";
      const y = get(b) ?? "";
      return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })) * sign;
    });
  };
  return { sort, toggle, apply, aria: (k) => (sort?.key === k ? sort.dir : "none") };
}

/** A column heading you can sort by: a button inside the th, with `aria-sort` on the th. */
export function SortTh({ label, id, s, className }: { label: string; id: string; s: { aria: (key: string) => "ascending" | "descending" | "none"; toggle: (key: string) => void }; className?: string }) {
  const state = s.aria(id);
  const Icon = state === "ascending" ? ChevronUp : state === "descending" ? ChevronDown : ChevronsUpDown;
  return (
    <Th sort={state} className={className}>
      <button type="button" onClick={() => s.toggle(id)} className="-mx-1 inline-flex min-h-8 items-center gap-1 rounded px-1 font-semibold hover:text-ink">
        {label}
        <Icon className="size-3.5" aria-hidden />
      </button>
    </Th>
  );
}

/** A search box that waits for a pause in typing before it changes the address (and so the query). */
export function SearchField({ label, name = "q", placeholder, className }: { label: string; name?: string; placeholder?: string; className?: string }) {
  const [value, setValue] = useParam(name);
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  useEffect(() => {
    if (text === value) return;
    const t = window.setTimeout(() => setValue(text), 300);
    return () => window.clearTimeout(t);
  }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
  return <Field label={label} className={className}>{(p) => <Input {...p} type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder={placeholder} />}</Field>;
}

/** A plain checkbox with its words and an optional hint; at least 24px to hit. */
export function Check2({ label, hint, checked, onChange, disabled }: { label: string; hint?: ReactNode; checked: boolean; onChange: (on: boolean) => void; disabled?: boolean }) {
  return (
    <label className={cx("flex min-h-6 items-start gap-2 text-body text-ink", disabled && "opacity-60")}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="mt-1 size-4 accent-[var(--primary)]" />
      <span>
        {label}
        {hint && <span className="block text-small text-muted">{hint}</span>}
      </span>
    </label>
  );
}

// ------------------------------------------------------------------ dialogs

/** A form in a modal. Escape closes it; the footer holds the one primary button. */
export function Dialog({ title, onClose, footer, children }: { title: string; onClose: () => void; footer?: ReactNode; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (dialog && !dialog.open) dialog.showModal();
    return () => {
      if (opener?.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-card border border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim"
    >
      <div className="max-h-[85vh] space-y-4 overflow-y-auto p-6">
        <h2 id={titleId} className="text-heading font-semibold">
          {title}
        </h2>
        {children}
        {footer && <div className="flex flex-wrap justify-end gap-2 pt-2">{footer}</div>}
      </div>
    </dialog>
  );
}

/**
 * The confirmation for the dangerous, global things: the person types the words before the button
 * works. Looks like the console's other confirmation (same buttons, same place).
 */
export function TypedConfirm({ title, typed, confirmLabel, busy, error, onConfirm, onCancel, children }: { title: string; typed: string; confirmLabel: string; busy?: boolean; error?: unknown; onConfirm: () => void; onCancel: () => void; children: ReactNode }) {
  const [text, setText] = useState("");
  const match = text.trim() === typed.trim();
  return (
    <Dialog
      title={title}
      onClose={onCancel}
      footer={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" busy={busy} disabled={!match} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="text-body text-ink-2">{children}</div>
      <Field label={`Type “${typed}” to confirm`}>{(p) => <Input {...p} value={text} onChange={(e) => setText(e.target.value)} autoComplete="off" autoFocus />}</Field>
      <Problem error={error} />
    </Dialog>
  );
}

export const lines = (text: string): string[] => text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);

/** An optional note, kept in the audit log, for any change a customer is affected by. */
export function NoteField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <Field label="Note" hint="Optional. Kept in the audit log.">
      {(p) => <Textarea {...p} rows={2} value={value} onChange={(e) => onChange(e.target.value)} className="min-h-16" />}
    </Field>
  );
}

/** The two kinds of customer, as the options of a select. */
export const KindOptions = () => (
  <>
    <option value="seller">{DICTIONARY.customer.name}</option>
    <option value="job_seeker">{DICTIONARY.job.name}</option>
  </>
);

export type Health = { tone: Tone; word: string };

/** One honest word for how a customer is doing, from fields the customer list holds. */
export function healthOf(row: Schemas["CustomerRowOut"]): Health {
  if (row.status === "suspended") return { tone: "error", word: "Suspended" };
  if (row.status === "paused") return { tone: "attention", word: "Runs paused" };
  if (row.status === "pending_deletion") return { tone: "error", word: "Waiting to be deleted" };
  if (row.status === "deleted") return { tone: "muted", word: "Deleted" };
  if (row.access === "read_only") return { tone: "error", word: "Access ended" };
  if (row.mailbox_problems > 0) return { tone: "attention", word: "Mailbox needs reconnecting" };
  const { remaining_milli: left, allowance } = row.credits;
  if (left !== null && allowance !== null && allowance > 0 && left <= allowance * 100) return { tone: "attention", word: "Low credits" };
  if (left !== null && allowance === 0) return { tone: "attention", word: "Low credits" };
  return { tone: "good", word: "OK" };
}
