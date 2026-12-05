/**
 * What we suggest: everything a job seeker's setup asks, read from their résumé (and any other
 * source) and offered as suggestions. Nothing is filled in for the person: each value is added
 * with one tap, a section with "Add all", the whole screen with "Add everything". A field nothing
 * could say is a question with one-tap answers; typing is behind "Other". Nothing here is saved:
 * Next puts what was added into the open fields of Check and confirm. What was added is kept in
 * this browser per draft, so a reload or Back loses none.
 */
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, FileText, Plus, User } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { ApiProblem, client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { lines } from "../../../lib/format";
import { Button, Callout, Input, Problem, Skeleton } from "../../../ui/core";
import type { SizeClass } from "../../../ui/CompanySize";
import { Drafting, ICON, SourceChip, sourceName, Tag, type Ref } from "./Found";
import { whyNot, type ProfileKey, type SeekerProfileState } from "./Profile";
import { useSources } from "./Sources";
import { roleGroups } from "./want";

type Out = Schemas["SuggestionsOut"];
type FieldOut = Schemas["SuggestionFieldOut"];

type Value = string | string[];
/** One suggested value: where it was read (`refs`), or how it was worked out (`reason`). */
type Item = { value: string; label: string; refs: Ref[]; reason: string };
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
      else items.push({ value, label: options.find((o) => o.value === value)?.label ?? value, refs, reason: str(s.reason) });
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
  return { key: raw.key, label: raw.label, section, required: raw.required, multi, choice, long: LONG.has(raw.key), items, options, quick, current };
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
  return { query, data, fields, picks, value, has, set, toggle, addAll, waitingIn, search, setSearch, next, origin, waiting };
}
export type SuggestState = ReturnType<typeof useSuggest>;

const PILL = "inline-flex h-6 max-w-full items-center gap-1 rounded-full bg-surface-3 px-2 text-small font-semibold text-ink-2";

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
function Pick({ on, label, name, long, onClick, children }: { on: boolean; label: string; /** Said in full where the label is short ("2 hours"). */ name?: string; long?: boolean; onClick: () => void; children?: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={name}
      onClick={onClick}
      className={cx(
        "press inline-flex min-h-8 max-w-full items-start gap-1.5 rounded-lg border px-2.5 py-1 text-left text-body transition-colors pointer-coarse:min-h-11 pointer-coarse:items-center",
        long && "min-w-0 flex-1 basis-64",
        on ? "border-primary bg-primary-soft font-medium text-primary-on-soft" : "border-line-strong bg-surface text-ink hover:border-primary",
      )}
    >
      {on ? <Check className="mt-1 size-3.5 shrink-0 pointer-coarse:mt-0" aria-hidden /> : <Plus className="mt-1 size-3.5 shrink-0 text-primary pointer-coarse:mt-0" aria-hidden />}
      <span className="min-w-0 [overflow-wrap:anywhere]">
        {label}
        {children}
      </span>
    </button>
  );
}

/** Typing, the last resort: closed until asked for. */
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
    return (
      <button type="button" aria-expanded={false} aria-label={`Type your own: ${field.label}`} onClick={() => setOpen(true)} className="press inline-flex min-h-8 items-center rounded-lg px-2.5 text-body font-semibold text-primary hover:bg-surface-2 pointer-coarse:min-h-11">
        {field.items.length || field.quick.length ? "Other" : "Type it"}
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

/** What a field shows: "added" once it holds a value, else a suggestion to add, a pick, or a question. */
const stateOf = (field: Field, sg: SuggestState) => (!blank(sg.value(field)) ? "added" : !field.items.length ? "ask" : !field.multi && field.items.length > 1 ? "pick" : "suggested");

function Row({ field, sg }: { field: Field; sg: SuggestState }) {
  const state = stateOf(field, sg);
  const [more, setMore] = useState(false);
  const now = sg.value(field);
  const suggested = (v: string) => field.items.some((i) => norm(i.value) === norm(v));
  // What the person added themselves (typed, a quick answer, or saved before): shown as added.
  const own = (field.multi ? list(now) : now ? [str(now)] : []).filter((v) => v !== ANY && !suggested(v));
  const offered = new Set([...field.items.map((i) => norm(i.value)), ...own.map(norm)]);
  const labelOf = (v: string) => field.options.find((o) => o.value === v)?.label ?? v;
  // A fixed set: what was not suggested stays one tap away, a long set behind "More".
  const rest = field.choice ? field.options.filter((o) => !offered.has(norm(o.value))) : [];
  const quick = field.choice ? [] : state === "ask" || own.length ? field.quick.filter((q) => !offered.has(norm(q.value))) : [];
  const restShown = more || field.options.length <= 6 ? rest : rest.slice(0, field.items.length || own.length ? 0 : 5);
  const groups = [...new Set(quick.map((q) => q.group))];
  const any = ANY_LABEL[field.key];
  const anyOn = field.multi ? list(now).includes(ANY) : now === ANY;
  // Words in a row share one chip for their sources; a sentence has its own beside it.
  const shared = !field.long && field.multi ? field.items.flatMap((i) => i.refs.map((r) => ({ ...r, value: i.label }))) : [];
  const reasons = [...new Set(field.items.map((i) => i.reason).filter(Boolean))];
  const inline = field.long || !field.multi;
  return (
    <li data-field={field.key} data-state={state} className="grid gap-x-4 gap-y-1.5 border-t border-line px-4 py-3 sm:grid-cols-[168px_minmax(0,1fr)]">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 sm:flex-col sm:items-start">
        <h3 className="text-small font-semibold text-ink">{field.label}</h3>
        {state === "pick" && <Tag tone="attention">Pick one</Tag>}
        {state === "ask" && <Tag tone="neutral">{field.required ? "Needed" : "Not in your sources"}</Tag>}
        {shared.length > 0 && <SourceChip refs={shared} about={field.label} />}
      </div>
      <div className="min-w-0 space-y-1.5">
        {state === "pick" && <p className="text-small text-muted">Your sources disagree. “Add all” takes the first, the one more of them give.</p>}
        <div role="group" aria-label={field.label} className={cx("flex flex-wrap gap-2", inline && "items-start")}>
          {field.items.map((item) =>
            inline ? (
              <span key={item.value} className="flex min-w-0 basis-full flex-wrap items-start gap-x-2 gap-y-1">
                <Pick on={sg.has(field, item.value)} label={item.label} long={field.long} onClick={() => sg.toggle(field, item.value)}>
                  {state === "pick" && item.refs[0] && <span className="block font-mono text-small font-normal text-muted">“{item.refs[0].quote}”</span>}
                </Pick>
                {(item.refs.length > 0 || item.reason) && <Origin about={`“${item.label}”`} items={[item]} many={false} />}
              </span>
            ) : (
              <Pick key={item.value} on={sg.has(field, item.value)} label={item.label} onClick={() => sg.toggle(field, item.value)} />
            ),
          )}
          {own.map((v) => (
            <Pick key={v} on label={labelOf(v)} long={field.long} onClick={() => sg.toggle(field, v)} />
          ))}
          {restShown.map((o) => (
            <Pick key={o.value} on={false} label={o.label} onClick={() => sg.toggle(field, o.value)} />
          ))}
          {groups.map((group) =>
            group ? (
              <span key={group} role="group" aria-label={group} className="flex basis-full flex-wrap items-center gap-2">
                <span className="w-16 text-small text-muted">{group}</span>
                {quick.filter((q) => q.group === group).map((q) => <Pick key={q.value} on={false} name={q.label} label={q.label.replace(` with ${group}`, "")} onClick={() => sg.toggle(field, q.value)} />)}
              </span>
            ) : (
              quick.filter((q) => !q.group).map((q) => <Pick key={q.value} on={false} label={q.label} onClick={() => sg.toggle(field, q.value)} />)
            ),
          )}
          {any && (state === "ask" || anyOn) && <Pick on={anyOn} label={any} onClick={() => sg.toggle(field, ANY)} />}
          {rest.length > restShown.length && (
            <button type="button" aria-expanded={false} onClick={() => setMore(true)} className="press inline-flex min-h-8 items-center rounded-lg px-2.5 text-body font-semibold text-primary hover:bg-surface-2 pointer-coarse:min-h-11">
              More {field.key === "regions" ? "places" : "choices"}
            </button>
          )}
          {!field.choice && <Other field={field} sg={sg} />}
        </div>
        {!inline && reasons.length > 0 && <p className="text-small text-muted">{reasons.join(". ")}.</p>}
      </div>
    </li>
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
  return (
    <div className="space-y-3" data-testid="suggest">
      <section aria-label="Your sources" className="space-y-1.5">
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
              Add more sources
            </button>
          </li>
        </ul>
        {unread.length > 0 && (
          <p data-testid="suggest-unread" className="text-small text-ink-2">
            We could use nothing from {unread.map((s) => sourceName(s.kind, s.label)).join(" or ")}.
          </p>
        )}
      </section>

      <p role="status" data-testid="suggest-counter" className="tnum text-body text-ink-2">
        <span className="font-semibold text-ink">{added}</span> added <span aria-hidden>·</span> <span className="font-semibold text-ink">{ask}</span> to answer
        {waiting > 0 && (
          <>
            {" "}
            <span aria-hidden>·</span> <span className="font-semibold text-ink">{waiting}</span> with suggestions to add
          </>
        )}
      </p>

      {data.sections.map((section) => {
        const mine = fields.filter((f) => f.section === section.key);
        const left = sg.waitingIn(mine);
        const done = mine.filter((f) => stateOf(f, sg) === "added").length;
        return (
          <section key={section.key} aria-labelledby={`suggest-${section.key}`} data-section={section.key} className="card">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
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
            <ul>
              {mine.map((field) => (
                <Row key={field.key} field={field} sg={sg} />
              ))}
            </ul>
          </section>
        );
      })}

      <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line bg-bg px-4 py-3 sm:-mx-6 sm:px-6 lg:mx-0 lg:px-0" data-testid="suggest-bar">
        <p className="min-w-0 flex-1 basis-64 text-small text-ink-2 max-sm:basis-full">
          <span className="font-semibold text-ink" data-testid="suggest-left">
            {waiting > 0 ? `${some(waiting, "field")} with suggestions to add.` : ask > 0 ? `${ask} to answer: one tap each, or leave ${ask === 1 ? "it" : "them"} empty.` : "Everything is added."}
          </span>{" "}
          <span className="max-sm:hidden">Nothing is saved until you tick “Everything here is true” on the next step.</span>
        </p>
        <span className="max-sm:hidden">{back}</span>
        {waiting > 0 && (
          <Button variant={added === 0 ? "primary" : "secondary"} onClick={() => sg.addAll(fields)} className="max-sm:flex-1 pointer-coarse:h-11">
            <Plus className="size-4" aria-hidden /> Add everything
          </Button>
        )}
        <Button variant={waiting > 0 && added === 0 ? "secondary" : "primary"} onClick={() => onNext(true)} className="max-sm:flex-1 pointer-coarse:h-11">
          Next: check and confirm <ArrowRight className="size-4" aria-hidden />
        </Button>
      </div>
    </div>
  );
}
