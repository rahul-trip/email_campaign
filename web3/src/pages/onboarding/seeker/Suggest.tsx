/**
 * What we suggest: everything a job seeker's setup asks, read from their résumé (and any other
 * source) and offered as suggestions. Nothing is filled in for the person: each value is added
 * with one tap, a section with "Add all", the whole screen with "Add everything". A field nothing
 * could say is a question with one-tap answers; typing is behind a "+" at the end of its row. Nothing here is saved:
 * Next puts what was added into the open fields of Check and confirm. What was added is kept in
 * this browser per draft, so a reload or Back loses none.
 */
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, FileText, Plus, User } from "lucide-react";
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode, type Ref as ReactRef } from "react";
import { ApiProblem, client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { lines } from "../../../lib/format";
import { Button, Callout, Input, Problem, Skeleton } from "../../../ui/core";
import type { SizeClass } from "../../../ui/CompanySize";
import type { PickGroup } from "../../../ui/PickMany";
import { Drafting, ICON, SourceChip, sourceName, Tag, type Ref } from "./Found";
import { whyNot, type ProfileKey, type SeekerProfileState } from "./Profile";
import { useSources } from "./Sources";
import { roleGroups } from "./want";

type Out = Schemas["SuggestionsOut"];
type FieldOut = Schemas["SuggestionFieldOut"];

type Value = string | string[];
/** One suggested value: where it was read (`refs`), or how it was worked out (`reason`). */
type Item = { value: string; label: string; refs: Ref[]; reason: string; /** A role's group, where the server says it ("current", "same", …). */ group?: string };
type Quick = { value: string; label: string; group: string };
export type Field = {
  key: string;
  label: string;
  section: string;
  required: boolean;
  /** Any number of values (skills, places), or one (name, notice period). */
  multi: boolean;
  /** One of a fixed set (places, company sizes): never typed. */
  choice: boolean;
  /** Sentences rather than words: one per line. */
  long: boolean;
  /** Nothing in the sources nor saved: asked under "Still to answer". */
  missing: boolean;
  items: Item[];
  options: { value: string; label: string }[];
  quick: Quick[];
  current: Value;
};

/** The job search's part of Check and confirm (the profile's part lives in the profile form). */
export type SearchPart = { where: string[]; sizes: SizeClass[]; titles: string[]; companies: string; avoid: string; links: string[] };
const SEARCH_KEY: Record<string, keyof SearchPart> = { regions: "where", company_sizes: "sizes", target_titles: "titles", kind: "companies", avoid: "avoid", contact_info: "links" };
/** A suggestion's field on the profile form. */
const PROFILE_KEY: Record<string, ProfileKey> = {
  signature_name: "name", signature_title: "signature_title", years: "years", location: "location", narrative: "narrative",
  technologies: "technologies", case_studies: "case_studies", roles_sought: "roles_sought", notice_period: "notice_period", overlap_hours: "overlap_hours",
}; // prettier-ignore

/** Text fields whose suggestions add up ("agencies, gambling") instead of competing. */
const COMBINE = new Set(["kind", "avoid"]);
const LONG = new Set(["narrative", "case_studies"]);
const MOST: Record<string, number> = { technologies: 30, case_studies: 30, roles_sought: 10, target_titles: 12, contact_info: 6 };
/** "It does not matter", as an answer: the field is answered, and saved empty. */
const ANY = "*";
const ANY_LABEL: Record<string, string> = { regions: "Anywhere", company_sizes: "Any size", kind: "Any kind", avoid: "Nothing to avoid" };

const str = (v: unknown) => (v === null || v === undefined ? "" : String(v).trim());
const norm = (v: string) => v.trim().toLowerCase();
const blank = (v: Value | undefined) => (v === undefined ? true : typeof v === "string" ? !v.trim() : v.length === 0);
const canon = (v: Value) => JSON.stringify(Array.isArray(v) ? v.map(str) : str(v));
const list = (v: Value) => (Array.isArray(v) ? v : v ? v.split(", ").filter(Boolean) : []);

function toField(raw: FieldOut, section: string, workspaceName: string): Field {
  const options = raw.options ?? [];
  const choice = raw.kind === "choice";
  const combine = COMBINE.has(raw.key);
  const multi = raw.kind === "list" || choice || combine;
  const items: Item[] = [];
  for (const s of raw.suggestions)
    for (const v of Array.isArray(s.value) ? s.value : [s.value]) {
      const value = str(v);
      if (!value) continue;
      const refs = (s.sources ?? []).filter((r) => r.quote);
      const found = items.find((i) => norm(i.value) === norm(value));
      if (found) found.refs.push(...refs.filter((r) => !found.refs.some((x) => x.kind === r.kind && x.label === r.label && x.quote === r.quote)));
      else items.push({ value, label: options.find((o) => o.value === value)?.label ?? value, refs, reason: str(s.reason), group: str(s.group) || undefined });
    }
  let quick: Quick[] = (raw.quick_answers ?? []).map((q) => ({ value: str(q.value), label: q.label, group: q.group ?? "" }));
  // Where the server has no ready answers, the few that cost nothing to offer.
  if (!quick.length && !items.length) {
    if (raw.key === "signature_name" && workspaceName) quick = [{ value: workspaceName, label: workspaceName, group: "" }];
    if (raw.key === "roles_sought") quick = roleGroups(undefined).flatMap((g) => g.options).slice(0, 6).map((r) => ({ value: r, label: r, group: "" })); // prettier-ignore
  }
  const saved = raw.current;
  const current: Value = multi
    ? Array.isArray(saved) ? saved.map(str).filter(Boolean) : str(saved).split(combine ? /,\s*/ : /[,\n]\s*/).filter(Boolean)
    : str(Array.isArray(saved) ? saved[0] : saved); // prettier-ignore
  return { key: raw.key, label: raw.label, section, required: raw.required, multi, choice, long: LONG.has(raw.key), missing: raw.missing, items, options, quick, current };
}

/** What the person added on this draft (`at`: when it was drafted). */
type Picks = {
  at: string;
  /** A field's value once the person touched it; untouched, it is what is saved already. */
  values: Record<string, Value>;
  /** What each field held here at the last Next, and what that put on Check and confirm. */
  sent: Record<string, string>;
  shown: Record<string, string>;
  search: SearchPart | null;
};
const NONE: Picks = { at: "", values: {}, sent: {}, shown: {}, search: null };
const kept = {
  read(key: string): Picks | null {
    try {
      const found = JSON.parse(window.localStorage.getItem(key) ?? "null") as Picks | null;
      return found && typeof found.at === "string" && found.values ? { ...NONE, ...found } : null;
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
const storeKey = (workspaceId: string) => `outbound.seeker-suggest.${workspaceId}`;
/** Whether Next was pressed on this browser's draft: setup then opens on Check and confirm. */
export const wentToConfirm = (workspaceId: string) => Object.keys(kept.read(storeKey(workspaceId))?.sent ?? {}).length > 0;

/** A value as Check and confirm holds it: "it does not matter" is empty there. */
const forConfirm = (field: Field, value: Value): Value => (field.multi ? list(value).filter((v) => v !== ANY) : value === ANY ? "" : value);

/** Keep this above the steps: Check and confirm shows where each value came from. */
export function useSuggest(profile: SeekerProfileState) {
  const { workspace } = useCurrent();
  const key = storeKey(workspace.id);
  // Asked for once the draft is there: while one is being made there is nothing to suggest yet.
  const waiting = profile.drafting || !profile.loaded;
  const query = useQuery({
    // A draft made here gives a new key: what was suggested before it is never shown in its place.
    queryKey: ["suggestions", workspace.id, profile.draft.submittedAt],
    queryFn: async (): Promise<Out | null> => {
      try {
        return (await ok(client.GET("/api/setup/suggestions"))) ?? null; // 204: no draft to suggest from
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
  const fields = useMemo(() => (data?.sections ?? []).flatMap((s) => s.fields.map((f) => toField(f, s.key, workspace.name))), [data, workspace.name]);
  const [stored, setStored] = useState<Picks>(() => kept.read(key) ?? NONE);
  const at = data?.drafted_at ?? "";
  // A new draft starts with nothing added.
  const picks = at && stored.at === at ? stored : { ...NONE, at };
  const change = (fn: (old: Picks) => Picks) =>
    setStored((old) => {
      const next = fn(at && old.at === at ? old : { ...NONE, at });
      kept.write(key, next);
      return next;
    });
  const valueIn = (p: Picks, field: Field): Value => p.values[field.key] ?? field.current;
  const value = (field: Field) => valueIn(picks, field);
  // Where the person lives, once added or typed here: the places to look it suggests (never added unasked).
  const locationField = fields.find((f) => f.key === "location");
  const lives = locationField ? str(value(locationField)) : "";
  const regionsFor = useQuery({
    queryKey: ["regions-for", workspace.id, lives],
    queryFn: async () => {
      try {
        return (await ok(client.GET("/api/setup/regions-for", { params: { query: { location: lives } } }))).suggestions;
      } catch (error) {
        if (error instanceof ApiProblem && error.status === 404) return []; // an older server
        throw error;
      }
    },
    enabled: Boolean(lives) && lives !== ANY,
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const regionOptions = fields.find((f) => f.key === "regions")?.options ?? [];
  const fromHome: Item[] = lives
    ? (regionsFor.data ?? []).flatMap((s) => {
        const v = str(s.value);
        return v ? [{ value: v, label: regionOptions.find((o) => o.value === v)?.label ?? v, refs: [], reason: str(s.reason) }] : [];
      })
    : [];
  const has = (field: Field, v: string) => (field.multi ? list(value(field)).some((x) => norm(x) === norm(v)) : norm(str(value(field))) === norm(v));
  const set = (field: Field, next: Value) => change((old) => ({ ...old, values: { ...old.values, [field.key]: next } }));
  /** Add a value, or take it away again. One value replaces another where a field holds one. */
  const toggle = (field: Field, v: string) => {
    const now = value(field);
    if (!field.multi) return set(field, has(field, v) ? "" : v);
    const before = list(now);
    const without = before.filter((x) => norm(x) !== norm(v));
    if (without.length !== before.length) return set(field, COMBINE.has(field.key) ? without.join(", ") : without);
    // "It does not matter" and a named value do not go together.
    const next = v === ANY ? [ANY] : [...before.filter((x) => x !== ANY), v].slice(0, MOST[field.key] ?? 30);
    set(field, COMBINE.has(field.key) ? next.join(", ") : next);
  };
  /** What "Add all" would add to a field: every suggestion of a list, the best one where a field holds one. */
  const toAdd = (p: Picks, field: Field): string[] => {
    const now = valueIn(p, field);
    if (!field.multi) return blank(now) && field.items[0] ? [field.items[0].value] : [];
    const have = list(now).filter((x) => x !== ANY).map(norm);
    // A full list takes no more: what is left over is not "waiting to be added".
    const room = Math.max(0, (MOST[field.key] ?? 30) - have.length);
    return field.items.map((i) => i.value).filter((v) => !have.includes(norm(v))).slice(0, room);
  };
  const addAll = (which: Field[]) =>
    change((old) => {
      const values = { ...old.values };
      for (const field of which) {
        const more = toAdd(old, field);
        if (!more.length) continue;
        if (!field.multi) values[field.key] = more[0]!;
        else {
          const next = [...list(valueIn(old, field)).filter((x) => x !== ANY), ...more].slice(0, MOST[field.key] ?? 30);
          values[field.key] = COMBINE.has(field.key) ? next.join(", ") : next;
        }
      }
      return { ...old, values };
    });
  const waitingIn = (which: Field[]) => which.filter((f) => toAdd(picks, f).length > 0).length;

  const search: SearchPart | null = picks.search;
  const setSearch = (patch: Partial<SearchPart>, from: SearchPart) => change((old) => ({ ...old, search: { ...(old.search ?? from), ...patch } }));
  /**
   * Put what was added into Check and confirm. A field changed here since the last Next takes its
   * value from here (emptied when nothing was added: nothing is filled in unasked); one left alone
   * here keeps what the person may have typed there. Nothing is saved or ticked.
   */
  const next = (from: SearchPart) => {
    const changed = fields.filter((f) => canon(value(f)) !== picks.sent[f.key]);
    const given: Record<string, unknown> = {};
    for (const f of fields) if (f.key in PROFILE_KEY && !blank(value(f))) given[f.key] = forConfirm(f, value(f));
    const form = profile.fillFound(given, Object.values(PROFILE_KEY), changed.flatMap((f) => (f.key in PROFILE_KEY ? [PROFILE_KEY[f.key]!] : []))); // prettier-ignore
    const part: SearchPart = { ...(picks.search ?? from) };
    const sent = { ...picks.sent };
    const shown = { ...picks.shown };
    for (const f of changed) {
      sent[f.key] = canon(value(f));
      const there = forConfirm(f, value(f));
      const slot = SEARCH_KEY[f.key];
      if (slot) Object.assign(part, { [slot]: typeof part[slot] === "string" ? list(there).join(", ") : list(there) });
      const formKey = PROFILE_KEY[f.key];
      shown[f.key] = formKey ? canon(f.key === "case_studies" ? lines(form.case_studies) : form[formKey]) : canon(part[slot!] as Value);
    }
    change((old) => ({ ...old, sent, shown, search: part }));
  };
  /**
   * Beside a field on Check and confirm: the sources its value came from, how it was worked out, or
   * "You" once the person typed it. `now`: what the field holds there.
   */
  const origin = (fieldKey: string, now: Value): ReactNode => {
    const field = fields.find((f) => f.key === fieldKey);
    if (!field || blank(now) || picks.shown[fieldKey] === undefined) return undefined;
    // Sentences one per line (achievements) are held there as one text: compared line by line.
    if (field.long && field.multi && typeof now === "string") now = lines(now);
    const values = Array.isArray(now) ? now : field.multi && !field.long ? list(now) : [now];
    const from = canon(now) === picks.shown[fieldKey] ? field.items.filter((i) => values.some((v) => norm(v) === norm(i.value))) : [];
    return <Origin about={field.label} items={from} many={field.multi} testid={`from-${fieldKey}`} />;
  };
  return { query, data, fields, picks, value, has, set, toggle, addAll, waitingIn, search, setSearch, next, origin, waiting, fromHome };
}
export type SuggestState = ReturnType<typeof useSuggest>;

const PILL = "inline-flex h-6 max-w-full items-center gap-1 rounded-full bg-surface-3 px-2 text-small font-semibold text-ink-2";
const LINK = "press inline-flex min-h-8 items-center rounded-lg px-2.5 text-body font-semibold text-primary hover:bg-surface-2 pointer-coarse:min-h-11";

/** Where values came from: the words read in a source, the reason they were worked out, or the person. */
function Origin({ about, items, many, testid }: { about: string; items: Item[]; many: boolean; testid?: string }) {
  const refs = items.flatMap((i) => i.refs.map((r) => (many ? { ...r, value: i.label } : r)));
  if (refs.length) return <SourceChip refs={refs} about={about} testid={testid} />;
  const reason = items.find((i) => i.reason)?.reason;
  if (reason)
    return (
      <span data-testid={testid} title={reason} className={cx(PILL, "font-normal")}>
        <span className="truncate">{reason}</span>
      </span>
    );
  return (
    <span data-testid={testid} className={PILL}>
      <User className="size-3.5" aria-hidden /> You
    </span>
  );
}

/** A value to add with one tap, or to take away again. */
function Pick({ on, label, name, long, clamp, clampRef, className, onClick, children }: { on: boolean; label: string; className?: string; /** Said in full where the label is short ("2 hours"). */ name?: string; long?: boolean; /** Only the first lines of a long label. */ clamp?: boolean; clampRef?: ReactRef<HTMLSpanElement>; onClick: () => void; children?: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={name}
      onClick={onClick}
      className={cx(
        "press inline-flex min-h-8 max-w-full items-start gap-1.5 rounded-lg border px-2.5 py-1 text-left text-body transition-colors pointer-coarse:min-h-11 pointer-coarse:items-center",
        long && "min-w-0 flex-1 basis-64",
        className,
        on ? "border-primary bg-primary-soft font-medium text-primary-on-soft" : "border-line-strong bg-surface text-ink hover:border-primary",
      )}
    >
      {on ? <Check className="mt-1 size-3.5 shrink-0 pointer-coarse:mt-0" aria-hidden /> : <Plus className="mt-1 size-3.5 shrink-0 text-primary pointer-coarse:mt-0" aria-hidden />}
      <span className="min-w-0 [overflow-wrap:anywhere]">
        {clampRef ? (
          <span ref={clampRef} className={clamp ? "line-clamp-4" : "block"}>
            {label}
          </span>
        ) : (
          label
        )}
        {children}
      </span>
    </button>
  );
}

/** A role, grouped by how it was found: the current role, others the résumé names (or with no known reason), the same line of work, related. */
type RoleGroup = "current" | "same" | "related" | "resume";
const ROLE_GROUPS: { key: RoleGroup; label: string }[] = [
  { key: "current", label: "Your current role" },
  { key: "resume", label: "From your résumé" },
  { key: "same", label: "Same line of work" },
  { key: "related", label: "Related" },
];
const RELATED = "Related to your current role:";
/** The server's group where it gives one; else read from the reason (an older server). */
const roleGroup = ({ group, reason }: Pick<Item, "group" | "reason">): RoleGroup =>
  ROLE_GROUPS.some((g) => g.key === group) ? (group as RoleGroup) : reason.startsWith("Your current role") ? "current" : reason.startsWith("Same line of work") ? "same" : reason.startsWith("Related") ? "related" : "resume";

/**
 * The options Check and confirm offers for a list What we suggest suggested ("roles_sought",
 * "target_titles"): the person's own line of work, never a generic list. Roles keep the groups
 * they had here; the field's other options (more titles of the same families) come after. What is
 * chosen already is left out: it is a chip above.
 */
export function suggestedOptions(sg: SuggestState, key: "roles_sought" | "target_titles", chosen: string[]): PickGroup[] {
  const field = sg.fields.find((f) => f.key === key);
  if (!field) return [];
  const taken = new Set(chosen.map(norm));
  const free = (labels: string[]) => labels.filter((l) => !taken.has(norm(l)));
  const groups: PickGroup[] =
    key === "roles_sought"
      ? ROLE_GROUPS.map((g) => ({ label: g.label, options: free(field.items.filter((i) => roleGroup(i) === g.key).map((i) => i.label)) }))
      : [{ label: "Usual for your roles", options: free(field.items.map((i) => i.label)) }];
  groups.push({ label: key === "roles_sought" ? "More in your line of work" : "More people to write to", options: free(field.options.map((o) => o.label)) });
  return groups.filter((g) => g.options.length);
}

/** A related role: why it is related shows on hover or focus, and is said in its name. */
function RelatedPick({ on, label, why, className, onClick }: { on: boolean; label: string; why: string; className?: string; onClick: () => void }) {
  if (!why) return <Pick on={on} label={label} className={className} onClick={onClick} />;
  return (
    <span className={cx("group/tip relative inline-flex max-w-full", className)}>
      <Pick on={on} label={label} name={`${label}, related: ${why}`} onClick={onClick} />
      <span aria-hidden className="pointer-events-none absolute bottom-full left-0 z-30 mb-1.5 hidden w-max max-w-64 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-small text-ink-2 shadow-3 group-focus-within/tip:block group-hover/tip:block">
        {why}
      </span>
    </span>
  );
}

/** A long text to add (what you do): its first four lines, and "Show all" where it runs on. */
function LongPick({ on, label, onClick, children }: { on: boolean; label: string; onClick: () => void; children?: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [over, setOver] = useState(false);
  const text = useRef<HTMLSpanElement>(null);
  const opened = useRef(open);
  opened.current = open;
  useLayoutEffect(() => {
    const el = text.current;
    if (!el) return;
    // Measured while folded only: unfolded, nothing runs over and the button must stay.
    const check = () => !opened.current && setOver(el.scrollHeight > el.clientHeight + 1);
    check();
    const watch = new ResizeObserver(check);
    watch.observe(el);
    return () => watch.disconnect();
  }, [label]);
  return (
    <>
      <Pick on={on} label={label} long clamp={!open} clampRef={text} onClick={onClick}>
        {children}
      </Pick>
      {over && (
        <button type="button" aria-expanded={open} aria-label={open ? "Show less of it" : "Show all of it"} onClick={() => setOpen(!open)} className={LINK}>
          {open ? "Show less" : "Show all"}
        </button>
      )}
    </>
  );
}

/** A list folded to its first few (and any added), with "Show N more". */
const FOLD = new Set(["contact_info", "case_studies"]);
const FIRST = 3;
/** Quick answers that are many words each (kind of company, what to avoid): the first few, then "More". */
const QUICK_FIRST = 4;
/** On a phone, a list of words (roles, skills, titles) shows this many before "Show N more". */
const PHONE_FIRST = 4;

/** "Roles you want": the suggestions under small headings, side by side under each; `tail` ends the last row. */
function RoleRows({ field, sg, tail }: { field: Field; sg: SuggestState; tail: ReactNode }) {
  const [open, setOpen] = useState(false);
  const groups = ROLE_GROUPS.map((g) => ({ ...g, items: field.items.filter((i) => roleGroup(i) === g.key) })).filter((g) => g.items.length);
  if (!groups.length) return <div className="flex flex-wrap gap-2">{tail}</div>;
  // On a phone, the first few (and any added); the rest behind "Show N more".
  let n = 0;
  const folded = (value: string) => !open && n++ >= PHONE_FIRST && !sg.has(field, value);
  const hide = groups.map((g) => g.items.map((i) => folded(i.value)));
  const hidden = hide.flat().filter(Boolean).length;
  return (
    // A group of one or two sits beside the next on a wide screen; a longer one has its own line.
    <div className="flex flex-wrap gap-x-6 gap-y-2">
      {groups.map((g, gi) => (
        <div key={g.key} role="group" aria-labelledby={`${field.key}-${g.key}`} data-group={g.key} className={cx("flex flex-wrap items-center gap-2", (g.items.length > 2 || gi === groups.length - 1) ? "basis-full" : "max-sm:basis-full", hide[gi]!.every(Boolean) && "max-sm:hidden")}>
          <h4 id={`${field.key}-${g.key}`} className="text-small text-muted max-sm:basis-full">
            {g.label}
          </h4>
          {g.items.map((item, i) =>
            g.key === "related" ? (
              <RelatedPick key={item.value} on={sg.has(field, item.value)} label={item.label} className={cx(hide[gi]![i] && "max-sm:hidden")} why={item.reason.startsWith(RELATED) ? item.reason.slice(RELATED.length).trim() : item.reason} onClick={() => sg.toggle(field, item.value)} />
            ) : (
              <Pick key={item.value} on={sg.has(field, item.value)} label={item.label} className={cx(hide[gi]![i] && "max-sm:hidden")} onClick={() => sg.toggle(field, item.value)} />
            ),
          )}
          {gi === groups.length - 1 && (
            <>
              {hidden > 0 && (
                <button type="button" aria-expanded={false} aria-label={`Show ${hidden} more: ${field.label}`} onClick={() => setOpen(true)} className={cx(LINK, "sm:hidden")}>
                  Show {hidden} more
                </button>
              )}
              {tail}
            </>
          )}
        </div>
      ))}
    </div>
  );
}

/** An achievement's first figure ("40%", "3.2x", "12M+"), set off so the row reads at a glance. */
function Figure({ text }: { text: string }) {
  const at = /\d[\d.,]*(?:\s?%|x\b|×|[kKmMbB]\+?|\+)?/.exec(text);
  if (!at) return <>{text}</>;
  return (
    <>
      {text.slice(0, at.index)}
      <span className="font-semibold text-primary">{at[0]}</span>
      {text.slice(at.index + at[0].length)}
    </>
  );
}

/** One achievement: the sentence, where it was read, and Add on the right. */
function Achievement({ field, item, sg }: { field: Field; item: Item; sg: SuggestState }) {
  const on = sg.has(field, item.value);
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-3 py-2">
      <p className="min-w-0 flex-1 basis-56 text-body text-ink [overflow-wrap:anywhere]">
        <Figure text={item.label} />
      </p>
      <span className="flex shrink-0 items-center gap-2">
        {(item.refs.length > 0 || item.reason) && <Origin about={`“${item.label}”`} items={[item]} many={false} />}
        {!item.refs.length && !item.reason && on && <Origin about={item.label} items={[]} many={false} />}
        <button
          type="button"
          aria-pressed={on}
          aria-label={`Add “${item.label}”`}
          onClick={() => sg.toggle(field, item.value)}
          className={cx("press inline-flex h-8 items-center gap-1 rounded-lg border px-2.5 text-small font-semibold transition-colors pointer-coarse:h-11", on ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink hover:border-primary")}
        >
          {on ? <Check className="size-3.5" aria-hidden /> : <Plus className="size-3.5 text-primary" aria-hidden />}
          {on ? "Added" : "Add"}
        </button>
      </span>
    </li>
  );
}

/** "Where you live" as said mid-sentence; a name that starts in capitals ("LinkedIn") stays. */
const lowerFirst = (s: string) => (/^[A-Z][a-z]/.test(s) ? s[0]!.toLowerCase() + s.slice(1) : s);

/** Typing, the last resort: closed until asked for, behind "+" (or "Type it" where typing is all there is). */
function Other({ field, sg }: { field: Field; sg: SuggestState }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const id = useId();
  const add = () => {
    const typed = text.trim();
    if (typed) {
      if (field.multi) for (const word of field.long ? [typed] : typed.split(",").map((w) => w.trim()).filter(Boolean)) if (!sg.has(field, word)) sg.toggle(field, word); // prettier-ignore
      if (!field.multi) sg.set(field, field.key === "years" ? typed.replace(/\D/g, "").slice(0, 2) : typed);
    }
    setText("");
    setOpen(false);
  };
  if (!open)
    return field.items.length || field.quick.length ? (
      <button
        type="button"
        aria-expanded={false}
        aria-label={`Add your own ${lowerFirst(field.label)}`}
        title={`Add your own ${lowerFirst(field.label)}`}
        onClick={() => setOpen(true)}
        className="press inline-flex size-8 shrink-0 items-center justify-center rounded-lg border border-dashed border-line-strong text-primary transition-colors hover:border-primary hover:bg-surface-2 pointer-coarse:size-11"
      >
        <Plus className="size-4" aria-hidden />
      </button>
    ) : (
      <button type="button" aria-expanded={false} aria-label={`Type your own: ${field.label}`} onClick={() => setOpen(true)} className={LINK}>
        Type it
      </button>
    );
  return (
    <form
      className="flex min-w-0 flex-1 basis-64 items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        event.stopPropagation();
        add();
      }}
    >
      <Input autoFocus id={id} data-other aria-label={`Your own: ${field.label}`} value={text} maxLength={field.long ? 600 : 200} inputMode={field.key === "years" ? "numeric" : undefined} onChange={(event) => setText(event.target.value)} className="min-w-0 flex-1" />
      <Button type="submit" variant="secondary" size="sm" className="pointer-coarse:h-11">
        Add
      </Button>
    </form>
  );
}

/**
 * Quick answers that are every pairing of two short lists ("4 hours with UK time"): asked as two
 * rows of chips, the first part "with" the second. Null where the answers are not such a grid.
 */
function asPairs(quick: Quick[]) {
  if (quick.length < 4 || quick.some((q) => !q.group || !q.label.endsWith(` with ${q.group}`))) return null;
  const partOf = (q: Quick) => q.label.slice(0, -` with ${q.group}`.length);
  const parts = [...new Set(quick.map(partOf))];
  const groups = [...new Set(quick.map((q) => q.group))];
  const find = (part: string, group: string) => quick.find((q) => q.group === group && partOf(q) === part);
  if (parts.length < 2 || groups.length < 2 || parts.some((p) => groups.some((g) => !find(p, g)))) return null;
  return { parts, groups, find, partOf, of: (value: string) => quick.find((q) => norm(q.value) === norm(value)) };
}

/** "2 hours" … "with" … "UK time": both halves of one answer, set once both are tapped. */
function PairAnswer({ field, sg, pairs }: { field: Field; sg: SuggestState; pairs: NonNullable<ReturnType<typeof asPairs>> }) {
  const chosen = pairs.of(str(sg.value(field)));
  const [part, setPart] = useState<string | null>(null);
  const [group, setGroup] = useState<string | null>(null);
  const nowPart = chosen ? pairs.partOf(chosen) : part;
  const nowGroup = chosen ? chosen.group : group;
  const choose = (p: string | null, g: string | null) => {
    const hit = p && g ? pairs.find(p, g) : undefined;
    setPart(hit ? null : p);
    setGroup(hit ? null : g);
    sg.set(field, hit ? hit.value : "");
  };
  return (
    <>
      <span role="group" aria-label={`${field.label}: how many`} className="flex flex-wrap gap-2">
        {pairs.parts.map((p) => (
          <Pick key={p} on={nowPart === p} label={p} onClick={() => choose(nowPart === p ? null : p, nowGroup)} />
        ))}
      </span>
      <span className="self-center text-small text-muted">with</span>
      <span role="group" aria-label={`${field.label}: with whom`} className="flex flex-wrap gap-2">
        {pairs.groups.map((g) => (
          <Pick key={g} on={nowGroup === g} label={g} onClick={() => choose(nowPart, nowGroup === g ? null : g)} />
        ))}
      </span>
    </>
  );
}

/** What a field shows: "added" once it holds a value, else a suggestion to add, a pick, or a question. */
const stateOf = (field: Field, sg: SuggestState) => (!blank(sg.value(field)) ? "added" : !field.items.length ? "ask" : !field.multi && field.items.length > 1 ? "pick" : "suggested");

/** Short fields that may share a row with the next short one on wider screens. */
const SHORT = new Set(["years", "location", "company_sizes", "kind", "avoid"]);
/** Nothing to tap: the field is only "Type it". */
const bare = (f: Field) => !f.items.length && !f.quick.length && !f.options.length && !ANY_LABEL[f.key];
/** Short: one of the short fields (kind and avoid only without their many-word answers, which need the width), one with only "Type it", or a single value suggested once. */
const short = (f: Field | undefined) => !!f && ((SHORT.has(f.key) && !(COMBINE.has(f.key) && f.quick.length)) || bare(f) || (!f.multi && !f.long && f.items.length === 1));
/** The fields of a list that sit two to a row: the short ones, where there are two or more (the grid packs them densely). */
function paired(fields: Field[]): Set<string> {
  const shorts = fields.filter(short);
  return new Set(shorts.length > 1 ? shorts.map((f) => f.key) : []);
}

function Row({ field, sg, half, asked }: { field: Field; sg: SuggestState; half: boolean; /** Under "Still to answer", which says it already. */ asked?: boolean }) {
  const state = stateOf(field, sg);
  const [more, setMore] = useState(false);
  const [unfolded, setUnfolded] = useState(false);
  const [moreQuick, setMoreQuick] = useState(false);
  const now = sg.value(field);
  const pairs = field.choice ? null : asPairs(field.quick);
  const suggested = (v: string) => field.items.some((i) => norm(i.value) === norm(v));
  // What the person added themselves (typed, a quick answer, or saved before): shown as added.
  const own = (field.multi ? list(now) : now ? [str(now)] : []).filter((v) => v !== ANY && !suggested(v) && !(pairs && pairs.of(v)));
  // Where to look: the places where the person lives suggests, not yet picked (never added unasked).
  const home = field.key === "regions" ? sg.fromHome.filter((i) => !sg.has(field, i.value)) : [];
  const offered = new Set([...field.items.map((i) => norm(i.value)), ...own.map(norm), ...home.map((i) => norm(i.value))]);
  // A long list shows its first few (and whatever is added); the rest behind "Show N more".
  const items = FOLD.has(field.key) && !unfolded ? field.items.filter((i, n) => n < FIRST || sg.has(field, i.value)) : field.items;
  const folded = field.items.length - items.length;
  // On a phone, a list of words shows its first few (and any added): the rest behind "Show N more".
  const [phoneOpen, setPhoneOpen] = useState(false);
  const phoneFold = !phoneOpen && field.multi && !field.long && !FOLD.has(field.key);
  const phoneHidden = (item: Item, n: number) => phoneFold && n >= PHONE_FIRST && !sg.has(field, item.value);
  const onPhoneHidden = items.filter(phoneHidden).length;
  const fold = (folded > 0 || (unfolded && field.items.length > FIRST)) && (
    <button type="button" aria-expanded={unfolded} aria-label={unfolded ? `Show fewer: ${field.label}` : `Show ${folded} more: ${field.label}`} onClick={() => setUnfolded(!unfolded)} className={cx(LINK, "self-start")}>
      {unfolded ? "Show fewer" : `Show ${folded} more`}
    </button>
  );
  const labelOf = (v: string) => field.options.find((o) => o.value === v)?.label ?? v;
  // A fixed set: what was not suggested stays one tap away, a long set behind "More".
  const rest = field.choice ? field.options.filter((o) => !offered.has(norm(o.value))) : [];
  const quick = field.choice || pairs ? [] : state === "ask" || own.length ? field.quick.filter((q) => !offered.has(norm(q.value))) : [];
  const restShown = more || field.options.length <= 6 ? rest : rest.slice(0, field.items.length || own.length ? 0 : 5);
  const groups = [...new Set(quick.map((q) => q.group))];
  // Answers many words long (kind of company, what to avoid): the first few, then "More".
  const plain = quick.filter((q) => !q.group);
  const plainShown = COMBINE.has(field.key) && !moreQuick ? plain.slice(0, QUICK_FIRST) : plain;
  const any = ANY_LABEL[field.key];
  const anyOn = field.multi ? list(now).includes(ANY) : now === ANY;
  // Words in a row share one chip for their sources; a sentence has its own beside it.
  const shared = !field.long && field.multi ? field.items.flatMap((i) => i.refs.map((r) => ({ ...r, value: i.label }))) : [];
  // Roles are grouped by why each is suggested; other lists say why in one line under them.
  const noted = field.key === "roles_sought";
  const reasons = noted ? [] : [...new Set(field.items.map((i) => i.reason).filter(Boolean))];
  const inline = field.long || !field.multi;
  // One long text (what you do): "+" sits beside it rather than on a line of its own.
  const tailIn = field.long && !field.multi && items.length === 1;
  const rows = field.long && field.multi;
  // Only typing is left: "Type it" sits beside the label instead of on a line of its own.
  const typeOnly = bare(field) && !own.length;
  const tag = state === "ask" && (asked ? field.required && "Needed" : field.required ? "Needed" : "Not in your sources");
  // What follows the suggestions: own values, quick answers, "More", and "+" to type one's own.
  const tail = (
    <>
      {home.length > 0 && (
        <span role="group" aria-label="From where you live" data-testid="from-home" className="flex basis-full flex-wrap items-center gap-2">
          <span className="text-small text-muted">{[...new Set(home.map((i) => i.reason).filter(Boolean))].join(". ") || "From where you live"}</span>
          {home.map((i) => (
            <Pick key={i.value} on={false} label={i.label} onClick={() => sg.toggle(field, i.value)} />
          ))}
        </span>
      )}
      {!rows && own.map((v) => (field.long ? <LongPick key={v} on label={labelOf(v)} onClick={() => sg.toggle(field, v)} /> : <Pick key={v} on label={labelOf(v)} onClick={() => sg.toggle(field, v)} />))}
      {restShown.map((o) => (
        <Pick key={o.value} on={false} label={o.label} onClick={() => sg.toggle(field, o.value)} />
      ))}
      {pairs && <PairAnswer field={field} sg={sg} pairs={pairs} />}
      {groups.map((group) =>
        group ? (
          <span key={group} role="group" aria-label={group} className="flex basis-full flex-wrap items-center gap-2">
            <span className="w-16 text-small text-muted">{group}</span>
            {quick
              .filter((q) => q.group === group)
              .map((q) => (
                <Pick key={q.value} on={false} name={q.label} label={q.label.replace(` with ${group}`, "")} onClick={() => sg.toggle(field, q.value)} />
              ))}
          </span>
        ) : (
          plainShown.map((q) => <Pick key={q.value} on={false} label={q.label} onClick={() => sg.toggle(field, q.value)} />)
        ),
      )}
      {any && (state === "ask" || anyOn) && <Pick on={anyOn} label={any} onClick={() => sg.toggle(field, ANY)} />}
      {plain.length > plainShown.length && (
        <button type="button" aria-expanded={false} aria-label={`More answers: ${field.label}`} onClick={() => setMoreQuick(true)} className={LINK}>
          More
        </button>
      )}
      {rest.length > restShown.length && (
        <button type="button" aria-expanded={false} onClick={() => setMore(true)} className={LINK}>
          More {field.key === "regions" ? "places" : "choices"}
        </button>
      )}
      {!field.choice && <Other field={field} sg={sg} />}
    </>
  );
  return (
    <li data-field={field.key} data-state={state} className={cx("min-w-0 space-y-1.5", !half && "sm:col-span-2")}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <h3 className="text-small font-semibold text-ink-2">{field.label}</h3>
        {state === "pick" && <Tag tone="attention">Pick one</Tag>}
        {state === "pick" && <span className="text-small text-muted">Your sources disagree. “Add all” takes the first, the one more of them give.</span>}
        {tag && <Tag tone="neutral">{tag}</Tag>}
        {shared.length > 0 && <SourceChip refs={shared} about={field.label} />}
        {typeOnly && <Other field={field} sg={sg} />}
      </div>
      {rows && (field.items.length > 0 || own.length > 0) && (
        <ul aria-label={field.label} className="divide-y divide-line rounded-lg border border-line">
          {items.map((item) => (
            <Achievement key={item.value} field={field} item={item} sg={sg} />
          ))}
          {own.map((v) => (
            <Achievement key={v} field={field} item={{ value: v, label: v, refs: [], reason: "" }} sg={sg} />
          ))}
        </ul>
      )}
      {!typeOnly &&
        (noted ? (
          <div role="group" aria-label={field.label}>
            <RoleRows field={field} sg={sg} tail={tail} />
          </div>
        ) : (
          <div role="group" aria-label={field.label} className={cx("flex flex-wrap gap-2", inline && "items-start")}>
            {!rows &&
              items.map((item, n) =>
                inline ? (
                  <span key={item.value} className={cx("flex min-w-0 max-w-full flex-wrap items-start gap-x-2 gap-y-1", field.long && field.items.length > 1 && "basis-full")}>
                    {field.long ? (
                      <LongPick on={sg.has(field, item.value)} label={item.label} onClick={() => sg.toggle(field, item.value)} />
                    ) : (
                      // Where sources disagree, each one's words are behind its source chip.
                      <Pick on={sg.has(field, item.value)} label={item.label} onClick={() => sg.toggle(field, item.value)} />
                    )}
                    {(item.refs.length > 0 || item.reason) && <Origin about={`“${item.label}”`} items={[item]} many={false} />}
                    {tailIn && tail}
                  </span>
                ) : (
                  <Pick key={item.value} on={sg.has(field, item.value)} label={item.label} className={cx(phoneHidden(item, n) && "max-sm:hidden")} onClick={() => sg.toggle(field, item.value)} />
                ),
              )}
            {onPhoneHidden > 0 && !rows && (
              <button type="button" aria-expanded={false} aria-label={`Show ${onPhoneHidden} more: ${field.label}`} onClick={() => setPhoneOpen(true)} className={cx(LINK, "sm:hidden")}>
                Show {onPhoneHidden} more
              </button>
            )}
            {fold}
            {!tailIn && tail}
          </div>
        ))}
      {!inline && reasons.length > 0 && <p className="text-small text-muted">{reasons.join(". ")}.</p>}
    </li>
  );
}

/** A section's fields: one column on a phone, short ones two to a row on wider screens (a later short one fills a gap). */
function Fields({ fields, sg, asked }: { fields: Field[]; sg: SuggestState; asked?: boolean }) {
  const half = paired(fields);
  return (
    <ul className="grid gap-x-6 gap-y-3 px-4 pb-4 sm:grid-flow-row-dense sm:grid-cols-2">
      {fields.map((field) => (
        <Row key={field.key} field={field} sg={sg} half={half.has(field.key)} asked={asked} />
      ))}
    </ul>
  );
}

const some = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function Suggestions({ sg, profile, back, onSources, onNext }: { sg: SuggestState; profile: SeekerProfileState; back: ReactNode; onSources: () => void; /** Open Check and confirm; `fill`: with what was added here. */ onNext: (fill: boolean) => void }) {
  const { data, fields } = sg;
  const why = whyNot(profile);
  const sources = useSources().data;
  // The résumé is there but nothing was read from it yet (added in Settings, or the draft never
  // started): read it now, once, instead of sending the person back for something they did.
  const nothing = !sg.waiting && sg.query.isSuccess && !data;
  const started = useRef(false);
  useEffect(() => {
    if (!nothing || !sources?.ready || why || started.current || profile.draft.isPending) return;
    started.current = true;
    profile.draft.mutate();
  }, [nothing, sources?.ready, why, profile.draft]);
  if (sg.query.isError) return <Problem error={sg.query.error} />;
  if (profile.drafting || (nothing && sources?.ready && !why)) return <Drafting />;
  if (!data && why)
    return (
      <Callout tone="attention" title="We could not read your résumé this time" className="max-sm:flex-col" action={<span className="flex flex-wrap gap-2">{profile.draft.data?.reason !== "daily_limit" && profile.draft.data?.reason !== "no_model" && <Button variant="secondary" size="sm" className="pointer-coarse:h-11" onClick={() => profile.draft.mutate()}>Try again</Button>}<Button size="sm" className="pointer-coarse:h-11" onClick={() => onNext(false)}>Fill it in myself</Button></span>}>
        <p role="status" data-testid="suggest-failed">
          {why.replace(" below", " on the next step")}
        </p>
      </Callout>
    ); // prettier-ignore
  if (!sg.waiting && sg.query.isSuccess && !data)
    return (
      <div className="card flex flex-wrap items-center gap-3 p-4" data-testid="suggest-none">
        <p className="min-w-0 flex-1 basis-64 text-body text-ink">Nothing is read yet. Upload your résumé: what we read in it is suggested here, each value with its source, for you to add with a tap.</p>
        <Button onClick={onSources}>Go to Your résumé</Button>
      </div>
    );
  if (!data) return <Skeleton rows={6} className="card p-4" />;

  const states = fields.map((f) => stateOf(f, sg));
  const added = states.filter((s) => s === "added").length;
  const ask = states.filter((s) => s === "ask").length;
  const waiting = sg.waitingIn(fields);
  const unread = data.sources.filter((s) => s.facts === 0);
  // Every question nothing could answer, together at the end; it stays there once answered.
  const missing = fields.filter((f) => f.missing);
  return (
    <div className="space-y-3" data-testid="suggest">
      <section aria-label="Your sources" className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <ul className="flex max-w-full flex-wrap items-center gap-2" data-testid="suggest-sources">
            {data.sources.map((s) => {
              const Icon = ICON[s.kind] ?? FileText;
              return (
                <li key={`${s.kind}:${s.label}`} className={cx("inline-flex h-8 max-w-full items-center gap-1.5 rounded-full px-3 text-small font-semibold", s.facts === 0 ? "bg-attention-soft text-attention" : "border border-line bg-surface text-ink-2")}>
                  <Icon className="size-4 shrink-0" aria-hidden /> <span className="truncate">{sourceName(s.kind, s.label)}</span> <span className={cx("tnum", s.facts > 0 && "font-normal text-muted")}>{s.facts}</span>
                  <span className="sr-only">{s.facts === 1 ? "fact read" : "facts read"}</span>
                </li>
              );
            })}
            <li>
              <button type="button" onClick={onSources} className="press inline-flex min-h-8 items-center rounded-lg px-2 text-small font-semibold text-primary hover:underline pointer-coarse:min-h-11">
                Add more sources (optional)
              </button>
            </li>
          </ul>
          <p role="status" data-testid="suggest-counter" className="tnum text-small text-ink-2">
            <span className="font-semibold text-ink">{added}</span> added <span aria-hidden>·</span> <span className="font-semibold text-ink">{ask}</span> to answer
          </p>
          {waiting > 0 && (
            <Button onClick={() => sg.addAll(fields)} className="ml-auto max-sm:w-full pointer-coarse:h-11">
              <Plus className="size-4" aria-hidden /> Add everything
            </Button>
          )}
        </div>
        {unread.length > 0 && (
          <p data-testid="suggest-unread" className="text-small text-ink-2">
            We could use nothing from {unread.map((s) => sourceName(s.kind, s.label)).join(" or ")}.
          </p>
        )}
      </section>

      {data.sections.map((section) => {
        const mine = fields.filter((f) => f.section === section.key && !f.missing);
        if (!mine.length) return null;
        const left = sg.waitingIn(mine);
        const done = mine.filter((f) => stateOf(f, sg) === "added").length;
        return (
          <section key={section.key} aria-labelledby={`suggest-${section.key}`} data-section={section.key} className="card">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 pt-3 pb-2">
              <h2 id={`suggest-${section.key}`} className="min-w-0 flex-1 text-heading font-semibold text-ink">
                {section.label}{" "}
                <span className="tnum text-small font-normal text-muted">
                  {done} of {mine.length} added
                </span>
              </h2>
              {left > 0 ? (
                <Button variant="secondary" size="sm" className="pointer-coarse:h-11" aria-label={`Add all: ${section.label}`} onClick={() => sg.addAll(mine)}>
                  <Plus className="size-4" aria-hidden /> Add all
                </Button>
              ) : (
                done > 0 && (
                  <span role="status" className="inline-flex items-center gap-1.5 text-small font-semibold text-good">
                    <Check className="size-4" aria-hidden /> All added
                  </span>
                )
              )}
            </div>
            <Fields fields={mine} sg={sg} />
          </section>
        );
      })}

      {missing.length > 0 && (
        <section aria-labelledby="suggest-ask" data-section="ask" className="card">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 pt-3 pb-2">
            <h2 id="suggest-ask" className="text-heading font-semibold text-ink">
              Still to answer
            </h2>
            <Tag tone="attention">To answer</Tag>
            <span className="text-small text-muted">Nothing in your sources says. One tap each, or leave them empty.</span>
          </div>
          <Fields fields={missing} sg={sg} asked />
        </section>
      )}

      <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line bg-bg px-4 py-3 sm:-mx-6 sm:px-6 lg:mx-0 lg:px-0" data-testid="suggest-bar">
        <p className="min-w-0 flex-1 basis-64 text-small text-ink-2 max-sm:basis-full">
          <span className="font-semibold text-ink" data-testid="suggest-left">
            {waiting > 0 ? `${some(waiting, "field")} with suggestions to add.` : ask > 0 ? `${ask} to answer: one tap each, or leave ${ask === 1 ? "it" : "them"} empty.` : "Everything is added."}
          </span>{" "}
          <span className="max-sm:hidden">Nothing is saved until you tick “Everything here is true” on the next step.</span>
        </p>
        <span className="max-sm:hidden">{back}</span>
        <Button variant={waiting > 0 ? "secondary" : "primary"} onClick={() => onNext(true)} className="max-sm:flex-1 pointer-coarse:h-11">
          Next: check and confirm <ArrowRight className="size-4" aria-hidden />
        </Button>
      </div>
    </div>
  );
}
