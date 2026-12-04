/**
 * What we found: every fact read from a job seeker's sources, with where it came from, between
 * About you and Your profile. Only two kinds of fact ask for the person: sources that disagree
 * (one is already picked, so nothing blocks) and facts no source gives. The rest is folded away
 * with its count. Nothing here is saved: "Fill my profile" puts the values into the open fields of
 * Your profile, where the person checks the wording and ticks. Choices are kept in this browser
 * per draft, so a reload or Back loses none.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, Briefcase, Check, ChevronDown, CodeXml, FileSearch, FileText, Globe, Loader2, Undo2, User, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { ApiProblem, client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { Button, Input, Kbd, Problem, Skeleton } from "../../../ui/core";
import { useFocusTrap } from "../../../ui/overlay";
import { OVERLAP_HINT, type ProfileKey, type SeekerProfileState } from "./Profile";
import { useSources } from "./Sources";

type Row = Schemas["FindingOut"];
type Ref = Schemas["FoundSourceRefOut"];
type Findings = Schemas["FindingsOut"];

const KIND: Record<string, string> = { resume: "Résumé", github: "GitHub", website: "Website", linkedin: "LinkedIn", document: "Document" };
const ICON: Record<string, typeof FileText> = { resume: FileText, github: CodeXml, website: Globe, linkedin: Briefcase, document: FileText };
/** A source in a few words: "Résumé", "GitHub · your-username", "your-site.dev". */
const sourceName = (kind: string, label: string) => (kind === "website" ? label : kind === "github" ? `GitHub · ${label}` : (KIND[kind] ?? kind));
const sameSource = (a: { kind: string; label: string }, b: { kind: string; label: string }) => a.kind === b.kind && a.label === b.label;

/** The fact's field on Your profile. A fact with none (links, a GitHub account's numbers) is only shown. */
const FORM_KEY: Record<string, ProfileKey> = {
  signature_name: "name", signature_title: "signature_title", location: "location", years: "years",
  technologies: "technologies", roles_sought: "roles_sought", case_studies: "case_studies",
  geographic_focus: "geographic_focus", notice_period: "notice_period", overlap_hours: "overlap_hours",
}; // prettier-ignore
const FOUND_KEYS = Object.values(FORM_KEY);
const LISTS = new Set(["technologies", "roles_sought", "case_studies"]);
/** Why a missing fact is worth adding, where that is not obvious. */
const WHY: Record<string, string> = {
  overlap_hours: OVERLAP_HINT,
  notice_period: "How soon you could start, e.g. 30 days",
  geographic_focus: "Remote, a country or a city",
  technologies: "Separate them with commas",
  roles_sought: "Separate them with commas",
  case_studies: "One thing you did, with its result",
};

const text = (value: unknown) => (Array.isArray(value) ? value.map(String).join(", ") : value === null || value === undefined ? "" : String(value));
const norm = (value: string) => value.trim().toLowerCase();
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** What the person chose on this draft (`at`: when it was drafted). */
type Picks = {
  at: string;
  /** Where sources disagree: the option's number, or "own" for what is typed in `own`. */
  pick: Record<string, number | "own">;
  own: Record<string, string>;
  /** A fact no source gives, typed here. */
  added: Record<string, string>;
  /** Facts left out of the profile. */
  out: string[];
  /** Items of a list left out. */
  dropped: Record<string, string[]>;
  /** "Looks right, use all agreed" was pressed. */
  accepted: boolean;
  /** What Fill put in each field of Your profile, and which of those the person typed here. */
  filled: Partial<Record<ProfileKey, string | string[]>>;
  typed: ProfileKey[];
};
const NONE: Picks = { at: "", pick: {}, own: {}, added: {}, out: [], dropped: {}, accepted: false, filled: {}, typed: [] };
const kept = {
  read(key: string): Picks | null {
    try {
      const found = JSON.parse(window.localStorage.getItem(key) ?? "null") as Picks | null;
      return found && typeof found.at === "string" ? { ...NONE, ...found } : null;
    } catch {
      return null;
    }
  },
  write(key: string, value: Picks) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* not kept */
    }
  },
};

const isInfo = (row: Row) => !(row.key in FORM_KEY);
const refsOf = (row: Row, picks: Picks): Ref[] => (row.status === "choose" ? (typeof picks.pick[row.key] === "number" ? (row.options?.[picks.pick[row.key] as number]?.sources ?? []) : picks.pick[row.key] === "own" ? [] : (row.options?.[0]?.sources ?? [])) : (row.sources ?? []));
const allRefs = (row: Row): Ref[] => [...(row.options ?? []).flatMap((o) => o.sources), ...(row.sources ?? [])];

/** Keep this above the steps: Your profile shows where each filled value came from. */
export function useFound(profile: SeekerProfileState) {
  const { workspace } = useCurrent();
  const key = `outbound.seeker-found.${workspace.id}`;
  // Asked for once the draft is there: while one is being made there is nothing to find yet.
  const waiting = profile.drafting || !profile.loaded;
  const query = useQuery({
    // A draft made here gives a new key: what was found before it is never shown, or acted on, in its place.
    queryKey: ["findings", workspace.id, profile.draft.submittedAt],
    queryFn: async (): Promise<Findings | null> => {
      try {
        return (await ok(client.GET("/api/setup/findings"))) ?? null; // 204: a draft from before, or none
      } catch (error) {
        if (error instanceof ApiProblem && error.status === 404) return null; // an older server
        throw error;
      }
    },
    enabled: !waiting,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const data = query.data ?? null;
  const [stored, setStored] = useState<Picks>(() => kept.read(key) ?? NONE);
  const at = data?.drafted_at ?? "";
  // A new draft starts with nothing chosen.
  const picks = at && stored.at === at ? stored : { ...NONE, at };
  const change = (fn: (old: Picks) => Picks) =>
    setStored((old) => {
      const next = fn(at && old.at === at ? old : { ...NONE, at });
      kept.write(key, next);
      return next;
    });
  const fill = useMutation({
    mutationFn: async () => {
      const rows = data?.fields ?? [];
      const choices: Record<string, string | number> = {};
      for (const row of rows) {
        const pick = picks.pick[row.key];
        if (row.status !== "choose" || pick === undefined) continue;
        if (typeof pick === "number") choices[row.key] = pick;
        else if (picks.own[row.key]?.trim()) choices[row.key] = picks.own[row.key]!.trim();
      }
      const include = Object.fromEntries(picks.out.map((k) => [k, false]));
      const { fields } = await ok(client.POST("/api/setup/findings/fill", { body: { choices, include } }));
      const typed: ProfileKey[] = [];
      for (const row of rows) {
        const form = FORM_KEY[row.key];
        if (!form) continue;
        const added = picks.added[row.key]?.trim();
        if (row.status === "missing" && added) {
          fields[row.key] = row.key === "years" ? Number(added) || null : row.key === "case_studies" ? [added] : LISTS.has(row.key) ? added.split(",").map((v) => v.trim()).filter(Boolean) : added; // prettier-ignore
          typed.push(form);
        }
        if (row.status === "choose" && picks.pick[row.key] === "own" && picks.own[row.key]?.trim()) typed.push(form);
        const dropped = (picks.dropped[row.key] ?? []).map(norm);
        if (dropped.length && Array.isArray(fields[row.key])) fields[row.key] = (fields[row.key] as unknown[]).map(String).filter((v) => !dropped.includes(norm(v)));
      }
      return { fields, typed };
    },
    onSuccess: ({ fields, typed }) => {
      // What was chosen here since the last fill wins over an edit made on Your profile meanwhile.
      const wanted = profile.asForm(fields);
      const changed = FOUND_KEYS.filter((k) => picks.filled[k] !== undefined && !same(picks.filled[k], wanted[k]));
      const next = profile.fillFound(fields, FOUND_KEYS, changed);
      change((old) => ({ ...old, filled: Object.fromEntries(FOUND_KEYS.map((k) => [k, next[k]])), typed }));
    },
  });
  /** Beside a field on Your profile: the sources its value came from, or "You" once the person typed it. */
  const chip = (form: ProfileKey): ReactNode => {
    const filled = picks.filled[form];
    const now = profile.form[form];
    if (!data || filled === undefined || (typeof now === "string" ? !now.trim() : now.length === 0)) return undefined;
    const row = data.fields.find((r) => FORM_KEY[r.key] === form);
    const refs = row ? refsOf(row, picks) : [];
    if (!same(now, filled) || picks.typed.includes(form) || !refs.length)
      return (
        <span data-testid={`from-${form}`} className="inline-flex h-6 items-center gap-1 rounded-full bg-surface-3 px-2 text-small font-semibold text-ink-2">
          <User className="size-3.5" aria-hidden /> You
        </span>
      );
    return <SourceChip refs={refs} about={row!.label} testid={`from-${form}`} />;
  };
  return { query, data, picks, change, fill, chip, waiting };
}
export type FoundState = ReturnType<typeof useFound>;

function useSmall() {
  const [small, setSmall] = useState(() => window.matchMedia("(max-width: 639px)").matches);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 639px)");
    const on = () => setSmall(media.matches);
    media.addEventListener("change", on);
    return () => media.removeEventListener("change", on);
  }, []);
  return small;
}

/** Each source and the words read there, exactly as they stand in it. */
function Evidence({ refs }: { refs: Ref[] }) {
  return (
    <ul className="space-y-3">
      {refs.map((ref) => {
        const Icon = ICON[ref.kind] ?? FileText;
        return (
          <li key={`${ref.kind}:${ref.label}`}>
            <p className="flex items-center gap-1.5 text-small font-semibold text-ink">
              <Icon className="size-4 shrink-0 text-muted" aria-hidden />
              <span className="min-w-0 [overflow-wrap:anywhere]">
                {KIND[ref.kind] ?? ref.kind}
                {ref.label && ref.label !== KIND[ref.kind] && <span className="font-normal text-muted"> · {ref.label}</span>}
              </span>
            </p>
            <blockquote className="mt-1 border-l-2 border-primary-line pl-2.5 font-mono text-small text-ink-2 [overflow-wrap:anywhere]">“{ref.quote}”</blockquote>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * "Résumé +2": the sources that give a value. Pointing at it or tabbing to it shows the words read
 * there; a click keeps them open. On a phone a tap opens them in a sheet from the bottom.
 */
export function SourceChip({ refs, about, testid }: { refs: Ref[]; about: string; testid?: string }) {
  const [open, setOpen] = useState<null | "peek" | "pin">(null);
  const [right, setRight] = useState(false);
  const small = useSmall();
  const box = useRef<HTMLSpanElement>(null);
  const sheet = useFocusTrap<HTMLDivElement>();
  const id = useId();
  useEffect(() => {
    if (open !== "pin") return;
    const away = (event: MouseEvent) => {
      if (!small && !box.current?.contains(event.target as Node)) setOpen(null);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(null);
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", escape);
    };
  }, [open, small]);
  const first = refs[0];
  if (!first) return null;
  const Icon = ICON[first.kind] ?? FileText;
  const show = (how: "peek" | "pin") => {
    const at = box.current?.getBoundingClientRect();
    if (at) setRight(at.left + 336 > window.innerWidth);
    setOpen(how);
  };
  const peek = () => !small && open === null && show("peek");
  const unpeek = () => open === "peek" && setOpen(null);
  return (
    <span ref={box} className="relative inline-flex" onMouseEnter={peek} onMouseLeave={unpeek}>
      <button
        type="button"
        data-testid={testid}
        data-source-chip
        aria-expanded={open === "pin"}
        aria-controls={open ? id : undefined}
        onFocus={peek}
        onBlur={unpeek}
        onClick={() => (open === "pin" ? setOpen(null) : show("pin"))}
        className={cx(
          "press inline-flex h-6 max-w-56 items-center gap-1 rounded-full border px-2 text-small font-semibold whitespace-nowrap transition-colors pointer-coarse:h-11 pointer-coarse:px-3",
          open === "pin" ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink-2 hover:border-primary hover:text-ink",
        )}
      >
        <Icon className="size-3.5 shrink-0" aria-hidden />
        <span className="truncate">{sourceName(first.kind, first.label)}</span>
        {refs.length > 1 && <span className="tnum text-muted">+{refs.length - 1}</span>}
        <span className="sr-only">: where {about} comes from</span>
      </button>
      {open && !small && (
        <span id={id} role="group" aria-label={`Where ${about} comes from`} data-testid="evidence" className={cx("absolute top-full z-30 mt-1 block w-80 rounded-xl border border-line bg-surface p-3 text-left font-normal whitespace-normal shadow-3", right ? "right-0" : "left-0")}>
          <Evidence refs={refs} />
          <span className="mt-2 block text-small text-muted">{open === "pin" ? "Kept open. Click the chip or press Esc to close." : "Read word for word in your source. Click to keep this open."}</span>
        </span>
      )}
      {open === "pin" &&
        small &&
        createPortal(
          <div className="fixed inset-0 z-50">
            <div className="absolute inset-0 animate-fade bg-scrim" onClick={() => setOpen(null)} aria-hidden />
            <div ref={sheet} id={id} role="dialog" aria-modal="true" aria-label={`Where ${about} comes from`} tabIndex={-1} data-testid="evidence-sheet" className="absolute inset-x-0 bottom-0 max-h-[75vh] animate-rise overflow-y-auto rounded-t-2xl border-t border-line bg-surface px-4 pt-4 pb-6 outline-none">
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-heading font-semibold text-ink">Where {about} comes from</h2>
                <button type="button" data-close onClick={() => setOpen(null)} aria-label="Close" className="press -mr-2 flex size-11 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink">
                  <X className="size-5" aria-hidden />
                </button>
              </div>
              <Evidence refs={refs} />
              <p className="mt-3 text-small text-muted">Read word for word in your source.</p>
            </div>
          </div>,
          document.body,
        )}
    </span>
  );
}

const Tag = ({ tone, children }: { tone: "attention" | "good" | "neutral"; children: ReactNode }) => (
  <span className={cx("inline-flex h-6 shrink-0 items-center gap-1 rounded-full px-2 text-small font-semibold whitespace-nowrap", tone === "attention" ? "bg-attention-soft text-attention" : tone === "good" ? "bg-good-soft text-good" : "bg-surface-3 text-ink-2")}>{children}</span>
);

const ROW = "outline-none focus:border-primary focus:ring-2 focus:ring-primary-line";

/** Sources disagree: one value each, ours already picked, or the person's own. */
function Choose({ row, f }: { row: Row; f: FoundState }) {
  const options = row.options ?? [];
  const pick = f.picks.pick[row.key];
  const at = pick ?? 0;
  const decided = pick !== undefined && (pick !== "own" || Boolean(f.picks.own[row.key]?.trim()));
  const set = (value: number | "own") => f.change((old) => ({ ...old, pick: { ...old.pick, [row.key]: value } }));
  const more = (options[0]?.sources.length ?? 0) > (options[1]?.sources.length ?? 0);
  return (
    <fieldset data-row="choose" data-key={row.key} data-options={options.length} tabIndex={-1} className={cx("min-w-0 rounded-control border border-line bg-surface p-3", ROW)}>
      <legend className="sr-only">{row.label}: your sources disagree, pick one</legend>
      <div className="mb-1 flex flex-wrap items-center gap-x-2 gap-y-1">
        <h3 aria-hidden className="text-body font-semibold text-ink">
          {row.label}
        </h3>
        {decided ? (
          <Tag tone="good">
            <Check className="size-3.5" aria-hidden /> Picked
          </Tag>
        ) : (
          <Tag tone="attention">Pick one</Tag>
        )}
        <span className="text-small text-muted sm:ml-auto">{more ? "Our pick is the one more sources give." : "Our pick is marked. Check it."}</span>
      </div>
      {options.map((option, i) => (
        <div key={i} className={cx("flex flex-wrap items-start gap-x-3 gap-y-1 rounded-lg px-2 py-1.5", at === i && "bg-primary-soft")}>
          <label className="flex min-w-0 flex-1 basis-56 cursor-pointer items-start gap-2.5 pointer-coarse:min-h-11">
            <input type="radio" name={`found-${row.key}`} checked={at === i} onChange={() => set(i)} onClick={() => set(i)} className="mt-1 size-4 shrink-0 accent-[var(--primary)]" />
            <span className="min-w-0">
              <span className="text-body font-medium text-ink [overflow-wrap:anywhere]">{text(option.value)}</span>
              {i === 0 && <span className="text-small text-muted"> · our pick</span>}
              {option.sources[0] && <span className="block font-mono text-small text-muted [overflow-wrap:anywhere]">“{option.sources[0].quote}”</span>}
            </span>
          </label>
          <SourceChip refs={option.sources} about={`“${text(option.value)}”`} />
        </div>
      ))}
      <div className={cx("flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg px-2 py-1.5", at === "own" && "bg-primary-soft")}>
        <label className="flex cursor-pointer items-center gap-2.5 pointer-coarse:min-h-11">
          <input type="radio" name={`found-${row.key}`} checked={at === "own"} onChange={() => set("own")} className="size-4 shrink-0 accent-[var(--primary)]" />
          <span className="text-body text-ink">Type my own</span>
        </label>
        {at === "own" && (
          <Input
            autoFocus
            data-own
            aria-label={`Your own: ${row.label}`}
            value={f.picks.own[row.key] ?? ""}
            maxLength={200}
            inputMode={row.key === "years" ? "numeric" : undefined}
            onChange={(event) => f.change((old) => ({ ...old, own: { ...old.own, [row.key]: event.target.value } }))}
            className="min-w-0 flex-1 basis-56"
          />
        )}
      </div>
    </fieldset>
  );
}

/** No source gives it: add it here, or leave it empty. */
function Missing({ row, f }: { row: Row; f: FoundState }) {
  const value = f.picks.added[row.key];
  const open = value !== undefined;
  const set = (next: string | undefined) =>
    f.change((old) => {
      const added = { ...old.added };
      if (next === undefined) delete added[row.key];
      else added[row.key] = next;
      return { ...old, added };
    });
  return (
    <div data-row="missing" data-key={row.key} tabIndex={-1} className={cx("flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 rounded-control border border-line bg-surface px-3 py-2", ROW)}>
      <span className="flex items-center gap-2 sm:w-52 sm:shrink-0">
        <span className="text-body font-semibold text-ink">{row.label}</span>
        {value?.trim() ? (
          <Tag tone="good">
            <Check className="size-3.5" aria-hidden /> Added
          </Tag>
        ) : (
          <Tag tone="neutral">Not found</Tag>
        )}
      </span>
      {open ? (
        <span className="min-w-0 flex-1 basis-56">
          <Input autoFocus data-add aria-label={`Add: ${row.label}`} value={value} maxLength={row.key === "years" ? 2 : 200} inputMode={row.key === "years" ? "numeric" : undefined} onChange={(event) => set(event.target.value)} />
          {WHY[row.key] && <span className="mt-1 block text-small text-muted">{WHY[row.key]}</span>}
        </span>
      ) : (
        <span className="min-w-0 flex-1 basis-40 text-small text-muted">None of your sources says it.</span>
      )}
      <Button variant={open ? "ghost" : "secondary"} size="sm" className="pointer-coarse:h-11" aria-label={`${open ? "Leave empty" : "Add"}: ${row.label}`} onClick={() => set(open ? undefined : "")}>
        {open ? "Leave empty" : "Add"}
      </Button>
    </div>
  );
}

/** Sources give it and none disagrees: one line, used unless the person leaves it out. */
function Agreed({ row, f }: { row: Row; f: FoundState }) {
  const info = isInfo(row);
  const out = f.picks.out.includes(row.key);
  const dropped = (f.picks.dropped[row.key] ?? []).map(norm);
  const refs = row.sources ?? [];
  const toggle = () => f.change((old) => ({ ...old, accepted: false, out: out ? old.out.filter((k) => k !== row.key) : [...old.out, row.key] }));
  const drop = (item: string) =>
    f.change((old) => {
      const before = old.dropped[row.key] ?? [];
      const has = before.map(norm).includes(norm(item));
      return { ...old, accepted: false, dropped: { ...old.dropped, [row.key]: has ? before.filter((v) => norm(v) !== norm(item)) : [...before, item] } };
    });
  const many = refs.length > 1;
  return (
    <li data-row="agreed" data-key={row.key} tabIndex={-1} className={cx("grid items-start gap-x-3 gap-y-1 border-t border-line px-4 py-2 sm:grid-cols-[150px_minmax(0,1fr)_auto]", ROW)}>
      <span className="text-small font-semibold text-ink-2 sm:pt-0.5">{row.label}</span>
      <span className={cx("min-w-0 text-body [overflow-wrap:anywhere]", out ? "text-muted line-through" : "text-ink")}>
        {Array.isArray(row.value) && !out ? (
          <span className={cx("flex flex-wrap gap-1.5", row.key === "case_studies" && "flex-col items-start")}>
            {row.value.map(String).map((item) => {
              const gone = dropped.includes(norm(item));
              return (
                <button
                  key={item}
                  type="button"
                  aria-pressed={!gone}
                  aria-label={gone ? `Put back ${item}` : `Leave out ${item}`}
                  title={gone ? "Put back" : "Leave out"}
                  onClick={() => drop(item)}
                  className={cx("press inline-flex min-h-7 items-center gap-1 rounded-lg border px-2 text-left text-small pointer-coarse:min-h-11", gone ? "border-line text-muted line-through" : "border-line-strong bg-surface-2 text-ink hover:border-primary")}
                >
                  {item}
                  {gone ? <Undo2 className="size-3.5 shrink-0" aria-hidden /> : <X className="size-3.5 shrink-0 text-muted" aria-hidden />}
                </button>
              );
            })}
          </span>
        ) : (
          text(row.value)
        )}
      </span>
      <span className="flex items-center gap-1 sm:justify-end">
        {info ? <span className="text-small text-muted">Shown only</span> : out ? <Tag tone="neutral">Left out</Tag> : many ? <span className="sr-only">Sources agree</span> : null}
        <SourceChip refs={refs} about={row.label} />
        {!info && (
          <button type="button" aria-pressed={out} aria-label={out ? `Put back ${row.label}` : `Leave out ${row.label}`} title={out ? "Put back" : "Leave out"} onClick={toggle} className="press flex size-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink pointer-coarse:size-11">
            {out ? <Undo2 className="size-4" aria-hidden /> : <X className="size-4" aria-hidden />}
          </button>
        )}
      </span>
    </li>
  );
}

/** While the draft is made: what is happening, and that the page can be left or reloaded. */
function Drafting() {
  const sources = useSources().data?.sources.filter((s) => !s.error) ?? [];
  return (
    <div className="card p-4" data-testid="found-drafting">
      <div role="status" className="flex items-start gap-3">
        <FileSearch className="mt-0.5 size-5 shrink-0 text-working" aria-hidden />
        <div className="min-w-0">
          <h2 className="text-heading font-semibold text-ink">Drafting your profile</h2>
          <p className="max-w-[68ch] text-body text-ink-2">
            We are reading {sources.length > 1 ? `your ${sources.length} sources` : "your sources"} and noting where each fact comes from. This takes about 20 seconds. You can stay here or reload the page: the draft carries on, and what we found opens here when it is ready.
          </p>
        </div>
      </div>
      {sources.length > 0 && (
        <ul aria-label="Being read" className="mt-3 flex flex-wrap gap-2">
          {sources.map((s) => {
            const Icon = ICON[s.kind] ?? FileText;
            return (
              <li key={s.id} className="inline-flex h-8 max-w-full items-center gap-1.5 rounded-full border border-line bg-surface-2 px-3 text-small text-ink-2">
                <Icon className="size-4 shrink-0 text-muted" aria-hidden />
                <span className="truncate">{KIND[s.kind] ?? s.kind}</span>
                <Loader2 className="size-3.5 shrink-0 animate-spin text-working" aria-hidden />
              </li>
            );
          })}
        </ul>
      )}
      <Skeleton rows={5} className="mt-4" />
    </div>
  );
}

const typing = (target: EventTarget | null) => target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) && !(target instanceof HTMLInputElement && target.type === "radio");

export function WhatWeFound({ f, profile, back, onSources, onProfile }: { f: FoundState; profile: SeekerProfileState; back: ReactNode; onSources: () => void; /** Open Your profile; `replace`: this step had nothing to show. */ onProfile: (replace?: boolean) => void }) {
  const [filter, setFilter] = useState<{ kind: string; label: string } | null>(null);
  const [openAgreed, setOpenAgreed] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const linkedin = useSources().data?.sources.some((s) => s.kind === "linkedin") ?? false;
  const { data, picks } = f;
  const nothing = !f.waiting && f.query.isSuccess && data === null;
  // A draft with nothing found beside it (made before this step existed): straight to Your profile, as before.
  const skip = nothing && (profile.hasDraft || Boolean(profile.draft.data));
  useEffect(() => {
    if (skip) onProfile(true);
  }, [skip]); // eslint-disable-line react-hooks/exhaustive-deps

  const rows = data?.fields ?? [];
  const shown = (row: Row) => !filter || allRefs(row).some((ref) => sameSource(ref, filter));
  const choose = rows.filter((r) => r.status === "choose" && !isInfo(r));
  const missing = rows.filter((r) => r.status === "missing" && !isInfo(r));
  const agreed = rows.filter((r) => r.status === "agrees" || r.status === "single");
  const toDecide = choose.filter((r) => picks.pick[r.key] === undefined || (picks.pick[r.key] === "own" && !picks.own[r.key]?.trim())).length;
  const notAdded = missing.filter((r) => !picks.added[r.key]?.trim()).length;
  // The counter counts what the Agreed section lists, read-only facts (a GitHub account) included, less what was left out.
  const used = agreed.filter((r) => !picks.out.includes(r.key)).length;
  const usable = agreed.filter((r) => !isInfo(r)).length;
  const acceptAll = () => {
    f.change((old) => ({ ...old, accepted: true, out: [], dropped: {} }));
    setOpenAgreed(false);
  };
  const fill = () => {
    if (!f.fill.isPending) f.fill.mutate(undefined, { onSuccess: () => onProfile() });
  };

  // The keyboard: J and K move between facts, 1 to 4 pick, E types, X leaves out, A uses all agreed, ⌘/Ctrl+Enter fills.
  const keys = useRef({ acceptAll, fill, f });
  keys.current = { acceptAll, fill, f };
  useEffect(() => {
    const on = (event: KeyboardEvent) => {
      const { acceptAll, fill, f } = keys.current;
      if (!f.data) return;
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        return fill();
      }
      if (event.metaKey || event.ctrlKey || event.altKey || typing(event.target)) return;
      const all = [...(box.current?.querySelectorAll<HTMLElement>("[data-row]") ?? [])];
      const here = (document.activeElement as HTMLElement | null)?.closest<HTMLElement>("[data-row]") ?? null;
      const key = event.key.toLowerCase();
      if (key === "j" || key === "k") {
        const at = here ? all.indexOf(here) : -1;
        const next = all[key === "j" ? Math.min(all.length - 1, at + 1) : Math.max(0, at - 1)];
        event.preventDefault();
        next?.focus();
        next?.scrollIntoView({ block: "nearest" });
        return;
      }
      if (key === "a") return acceptAll();
      if (!here) return;
      const fact = here.dataset.key!;
      const kind = here.dataset.row;
      if (kind === "choose" && /^[1-9]$/.test(key)) {
        const n = Number(key) - 1;
        const options = Number(here.dataset.options);
        if (n > options) return;
        event.preventDefault();
        f.change((old) => ({ ...old, pick: { ...old.pick, [fact]: n === options ? "own" : n } }));
      } else if (key === "e" && kind === "choose") {
        event.preventDefault();
        f.change((old) => ({ ...old, pick: { ...old.pick, [fact]: "own" } }));
      } else if (key === "e" && kind === "missing") {
        event.preventDefault();
        if (f.picks.added[fact] === undefined) f.change((old) => ({ ...old, added: { ...old.added, [fact]: "" } }));
        else here.querySelector<HTMLElement>("[data-add]")?.focus();
      } else if (key === "x" && kind === "agreed" && fact in FORM_KEY) {
        event.preventDefault();
        f.change((old) => ({ ...old, accepted: false, out: old.out.includes(fact) ? old.out.filter((k) => k !== fact) : [...old.out, fact] }));
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  if (f.query.isError) return <Problem error={f.query.error} />;
  if (profile.drafting) return <Drafting />;
  if (nothing && !skip)
    return (
      <div className="card flex flex-wrap items-center gap-3 p-4" data-testid="found-none">
        <p className="min-w-0 flex-1 basis-64 text-body text-ink">Nothing is drafted yet. Add at least two sources on About you and press Draft my profile: what we read there is listed here, each fact with its source.</p>
        <Button onClick={onSources}>Go to About you</Button>
      </div>
    );
  if (!data) return <Skeleton rows={6} className="card p-4" />;

  const unread = data.sources.filter((s) => s.facts === 0);
  const needs = [...choose, ...missing].filter(shown);
  const agreedShown = agreed.filter(shown);
  const preview = agreed.map((r) => r.label);
  return (
    <div ref={box} className="space-y-3" data-testid="found">
      <section aria-label="Your sources" className="space-y-1.5">
        <ul className="relative flex max-w-full gap-2 overflow-x-auto pb-1 sm:flex-wrap" data-testid="found-sources">
          {data.sources.map((s) => {
            const Icon = ICON[s.kind] ?? FileText;
            const on = filter !== null && sameSource(filter, s);
            const name = sourceName(s.kind, s.label);
            return (
              <li key={`${s.kind}:${s.label}`} className="shrink-0">
                {s.facts === 0 ? (
                  <span className="inline-flex h-8 items-center gap-1.5 rounded-full bg-attention-soft px-3 text-small font-semibold text-attention pointer-coarse:h-11">
                    <Icon className="size-4" aria-hidden /> {name} <span className="tnum">0</span>
                    <span className="sr-only">facts: nothing was read from it</span>
                  </span>
                ) : (
                  <button
                    type="button"
                    aria-pressed={on}
                    title={on ? "Show every fact" : `Show only what ${name} gives`}
                    onClick={() => {
                      setFilter(on ? null : { kind: s.kind, label: s.label });
                      if (!on) setOpenAgreed(true);
                    }}
                    className={cx("press inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-small font-semibold pointer-coarse:h-11", on ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink-2 hover:border-primary hover:text-ink")}
                  >
                    <Icon className="size-4" aria-hidden /> {name} <span className="tnum font-normal text-muted">{s.facts}</span>
                    <span className="sr-only">{s.facts === 1 ? "fact" : "facts"}</span>
                  </button>
                )}
              </li>
            );
          })}
        </ul>
        {(unread.length > 0 || (linkedin && !data.sources.some((s) => s.kind === "linkedin"))) && (
          <p data-testid="found-unread" className="text-small text-ink-2">
            {unread.length > 0 ? `We could use nothing from ${unread.map((s) => sourceName(s.kind, s.label)).join(" or ")}.` : "Your LinkedIn address is shown on your page, but it is not read."}{" "}
            {(linkedin || unread.some((s) => s.kind === "linkedin")) && "For LinkedIn, add its PDF export. "}
            <button type="button" onClick={onSources} className="font-semibold text-primary hover:underline pointer-coarse:min-h-11">
              Open About you
            </button>
          </p>
        )}
        {filter && (
          <p className="text-small text-ink-2" role="status">
            Showing only what {sourceName(filter.kind, filter.label)} gives.{" "}
            <button type="button" onClick={() => setFilter(null)} className="font-semibold text-primary hover:underline pointer-coarse:min-h-11">
              Show everything
            </button>
          </p>
        )}
      </section>

      <p role="status" data-testid="found-counter" className="tnum text-body text-ink-2">
        <span className="font-semibold text-ink">{toDecide}</span> to decide <span aria-hidden>·</span> <span className="font-semibold text-ink">{notAdded}</span> missing <span aria-hidden>·</span> <span className="font-semibold text-ink">{used}</span> agreed
      </p>

      <section aria-labelledby="found-needs" className="space-y-2">
        <h2 id="found-needs" className="text-heading font-semibold text-ink">
          Needs you <span className="tnum font-normal text-muted">{choose.length + missing.length}</span>
        </h2>
        {needs.length === 0 ? (
          <p className="card px-4 py-3 text-body text-ink-2" data-testid="found-clear">
            {filter ? "Nothing from this source needs you." : "Nothing needs you: your sources agree, and none of the facts we look for is missing."}
          </p>
        ) : (
          needs.map((row) => (row.status === "choose" ? <Choose key={row.key} row={row} f={f} /> : <Missing key={row.key} row={row} f={f} />))
        )}
      </section>

      <section aria-labelledby="found-agreed" className="card">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
          <button type="button" aria-expanded={openAgreed} aria-controls="found-agreed-list" onClick={() => setOpenAgreed(!openAgreed)} className="flex min-w-0 flex-1 basis-56 items-center gap-2 text-left pointer-coarse:min-h-11">
            <ChevronDown className={cx("size-4 shrink-0 text-muted transition-transform", !openAgreed && "-rotate-90")} aria-hidden />
            <span className="min-w-0">
              <span id="found-agreed" className="text-heading font-semibold text-ink">
                Agreed <span className="tnum font-normal text-muted">{agreed.length}</span>
              </span>
              {!openAgreed && <span className="block truncate text-small text-muted">{preview.join(", ")}</span>}
            </span>
          </button>
          {picks.accepted ? (
            <span data-testid="found-accepted" role="status" className="inline-flex items-center gap-1.5 text-small font-semibold text-good">
              <Check className="size-4" aria-hidden /> All {usable} will be used
            </span>
          ) : (
            usable > 0 && (
              <Button variant="secondary" size="sm" className="pointer-coarse:h-11" onClick={acceptAll}>
                Looks right, use all agreed
              </Button>
            )
          )}
        </div>
        {openAgreed && (
          <ul id="found-agreed-list">
            {agreedShown.map((row) => (
              <Agreed key={row.key} row={row} f={f} />
            ))}
            {agreedShown.length === 0 && <li className="border-t border-line px-4 py-2 text-small text-muted">Nothing here from this source.</li>}
          </ul>
        )}
      </section>

      <p className="hidden flex-wrap items-center gap-x-3 gap-y-1 text-small text-muted lg:flex pointer-coarse:hidden" data-testid="found-keys">
        <span>
          <Kbd>J</Kbd> <Kbd>K</Kbd> move
        </span>
        <span>
          <Kbd>1</Kbd>–<Kbd>4</Kbd> pick
        </span>
        <span>
          <Kbd>E</Kbd> type or add
        </span>
        <span>
          <Kbd>X</Kbd> leave out
        </span>
        <span>
          <Kbd>A</Kbd> use all agreed
        </span>
        <span>
          <Kbd>⌘</Kbd> <Kbd>Enter</Kbd> fill my profile
        </span>
      </p>

      <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line bg-bg px-4 py-3 sm:-mx-6 sm:px-6 lg:mx-0 lg:px-0" data-testid="found-bar">
        <p className="min-w-0 flex-1 basis-64 text-small text-ink-2 max-sm:basis-full">
          <span className="font-semibold text-ink" data-testid="found-left">
            {toDecide > 0 ? `${toDecide} still to decide. We use our pick if you don't.` : notAdded > 0 ? `${notAdded} not found ${notAdded === 1 ? "stays" : "stay"} empty unless you add ${notAdded === 1 ? "it" : "them"}.` : "Everything is decided."}
          </span>{" "}
          <span className="max-sm:hidden">Nothing is saved until you tick “Everything here is true” on the next step.</span>
        </p>
        <span className="max-sm:hidden">{back}</span>
        <Button busy={f.fill.isPending} onClick={fill} className="max-sm:order-first max-sm:w-full pointer-coarse:h-11">
          Fill my profile <ArrowRight className="size-4" aria-hidden />
        </Button>
        <Problem error={f.fill.error} className="basis-full" />
      </div>
    </div>
  );
}
