/**
 * A job seeker's profile: drafted by a model from their sources, checked and confirmed by them.
 * Saving is the confirmation. Until then the draft and the person's edits are kept in this
 * browser (per workspace), so a reload, "Later" or Back loses nothing. Setup and Settings share it:
 * setup confirms two parts (you, your work); Settings shows every part.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, FileSearch, Sparkles } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ApiProblem, client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { lines } from "../../../lib/format";
import { day } from "../../../lib/usage";
import { Button, Callout, Input, Problem, Select, Skeleton, Textarea } from "../../../ui/core";
import { FormField, TagInput, type FieldProps } from "./fields";
import { useSources } from "./Sources";
import { MAX_JSON_BYTES, PROFILE_PROMPT, readProfileJson, type ReadJson } from "../../../lib/profilePrompt";
import { PickMany } from "../../../ui/PickMany";
import { roleGroups } from "./want";

type Text = "name" | "signature_title" | "years" | "narrative" | "case_studies" | "location" | "geographic_focus" | "notice_period" | "overlap_hours" | "outreach_goal" | "industry" | "mission" | "value_propositions" | "greeting" | "postal_address";
type Tags = "technologies" | "roles_sought" | "target_verticals" | "style_examples";
type Form = Record<Text, string> & Record<Tags, string[]>;
export type ProfileKey = keyof Form;

const EMPTY: Form = {
  name: "", signature_title: "", years: "", narrative: "", case_studies: "", location: "", geographic_focus: "", notice_period: "", overlap_hours: "", outreach_goal: "", industry: "", mission: "", value_propositions: "", greeting: "", postal_address: "",
  technologies: [], roles_sought: [], target_verticals: [], style_examples: [],
}; // prettier-ignore
const TAGS = ["technologies", "roles_sought", "target_verticals", "style_examples"] as const;
const LINES = ["case_studies", "value_propositions"] as const;
const KEYS = Object.keys(EMPTY) as (keyof Form)[];

const list = (value: unknown) => (Array.isArray(value) ? value.map(String) : []);

/** What the server holds or drafted, as the form shows it. */
function toForm(from: Record<string, unknown>): Form {
  const form = { ...EMPTY };
  for (const key of KEYS) {
    if ((TAGS as readonly string[]).includes(key)) form[key as Tags] = list(from[key]);
    else if ((LINES as readonly string[]).includes(key)) form[key as Text] = list(from[key]).join("\n");
    else if (key !== "name") form[key as Text] = from[key] === null || from[key] === undefined ? "" : String(from[key]);
  }
  // One name: it signs the notes and is who the profile is about.
  form.name = String(from.signature_name || from.company_name || "");
  return form;
}

const blank = (value: string | string[]) => (typeof value === "string" ? !value.trim() : value.length === 0);
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

const FAILED = "We could not draft your profile this time. Try again, or fill it in yourself below.";
const WHY: Record<string, string> = {
  no_model: "Drafting is not available right now. Fill in your profile yourself below.",
  daily_limit: "Your profile was already drafted five times in the last day. Fill it in yourself, or draft it again tomorrow.",
  model_failed: FAILED,
};
/** Why there is no draft, in one plain sentence, or null. A failed request never shows its raw error. */
export const whyNot = (p: SeekerProfileState) => {
  if (p.draft.isError) return FAILED;
  return p.draft.data && !p.draft.data.drafted ? (WHY[p.draft.data.reason ?? ""] ?? FAILED) : null;
};

/** The fields the "What you want" step asks for, saved there without confirming the profile. */
export const LOOKING = ["roles_sought", "geographic_focus", "notice_period", "overlap_hours"] as const;

/** Which sources a draft was made from: a draft from other sources is drafted again. */
const signature = (sources: Schemas["CandidateSourceOut"][]) =>
  sources
    .map((s) => `${s.id}:${s.read_at ?? ""}`)
    .sort()
    .join(",");

/** A read time as one value, whichever way the time is written ("…Z", "+00:00", microseconds). */
const stamp = (time: string) => {
  const ms = Date.parse(time);
  return Number.isNaN(ms) ? time : String(ms);
};
const normal = (parts: string[]) =>
  parts
    .map((part) => {
      const at = part.indexOf(":");
      return at < 0 ? part : `${part.slice(0, at)}:${stamp(part.slice(at + 1))}`;
    })
    .sort()
    .join("|");
/**
 * Whether a draft kept on the server was made from the sources there are now. The server signs
 * only what it could draft from (read, no error, some text or facts): a LinkedIn address alone is not.
 */
const draftFits = (signed: string, sources: Schemas["CandidateSourceOut"][]) =>
  normal(signed ? signed.split("|") : []) ===
  normal(sources.filter((s) => !s.error && (s.characters > 0 || Object.keys(s.facts ?? {}).length > 0)).map((s) => `${s.id}:${s.read_at ?? ""}`));

type Stored = { sig: string; form: Form; drafted: Form | null };
const storeKey = (workspaceId: string) => `outbound.seeker-profile.${workspaceId}`;
/** The browser may refuse storage (private window, blocked site data): then nothing is kept. */
const store = {
  read(key: string): Stored | null {
    try {
      const raw = window.localStorage.getItem(key);
      const found = raw ? (JSON.parse(raw) as Stored) : null;
      return found && typeof found.sig === "string" && found.form ? { ...found, form: { ...EMPTY, ...found.form } } : null;
    } catch {
      return null;
    }
  },
  write(key: string, value: Stored) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* not kept */
    }
  },
  clear(key: string) {
    try {
      window.localStorage.removeItem(key);
    } catch {
      /* nothing to clear */
    }
  },
};

/** When this browser started a draft, so a reload while it runs waits for it instead of showing an empty form. */
const drafting = {
  mark(key: string) {
    try {
      window.localStorage.setItem(`${key}.drafting`, String(Date.now()));
    } catch {
      /* not kept */
    }
  },
  clear(key: string) {
    try {
      window.localStorage.removeItem(`${key}.drafting`);
    } catch {
      /* nothing to clear */
    }
  },
  recent(key: string): boolean {
    try {
      return Date.now() - Number(window.localStorage.getItem(`${key}.drafting`) ?? 0) < 120_000;
    } catch {
      return false;
    }
  },
};

type Errors = Partial<Record<"name" | "narrative" | "years" | "case_studies" | "value_propositions" | "true", string>>;

/** Keep this above the steps, so going back to add a source does not lose what was typed. */
export function useSeekerProfile() {
  const queryClient = useQueryClient();
  const { workspace } = useCurrent();
  const query = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")) });
  const saved = query.data as Record<string, unknown> | undefined;
  const sources = useSources();
  const sig = sources.data ? signature(sources.data.sources) : undefined;
  const sigNow = useRef(sig);
  sigNow.current = sig;
  const key = storeKey(workspace.id);
  // Only country rules need an address: a country's footer may print it.
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const rulesOn = settings.data?.country_rules === "on";
  const [form, setForm] = useState<Form>(EMPTY);
  const [base, setBase] = useState<Form>(EMPTY); // what the server holds, as the form shows it
  const [isTrue, setIsTrue] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  // What the last draft put in: replaced by a newer draft while the person has not changed it.
  const drafted = useRef<Form>(EMPTY);
  // The sources the current draft was made from, or null when there is no draft.
  const [draftSig, setDraftSig] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  // No draft kept in this browser: the server keeps the newest for a day (another browser, cleared storage).
  const [askServer, setAskServer] = useState(false);
  useEffect(() => {
    // Waits for the sources too, to know whether a kept draft still fits them.
    if (!saved || loaded || (sig === undefined && !sources.isError)) return;
    setLoaded(true);
    const form = toForm(saved);
    const start = { ...form, name: form.name || workspace.name };
    setBase(start);
    const kept = store.read(key);
    if (kept && kept.sig === sig) {
      setForm(kept.form);
      if (kept.drafted) {
        drafted.current = kept.drafted;
        setDraftSig(kept.sig);
      }
    } else {
      if (kept) store.clear(key);
      setForm(start);
      setAskServer(true);
    }
  }, [saved, loaded, sig, sources.isError, workspace.name, key]);
  // Keep the unconfirmed draft and edits; a draft from other sources is dropped (edits stay in the form).
  useEffect(() => {
    if (!loaded || sig === undefined) return;
    if (draftSig && draftSig !== sig) {
      store.clear(key);
      setDraftSig(null);
      return;
    }
    if (!draftSig && same(form, base)) store.clear(key);
    else store.write(key, { sig, form, drafted: draftSig ? drafted.current : null });
  }, [loaded, sig, draftSig, form, base, key]);

  /** A draft fills what is empty, or what the last draft put in and the person has not changed. */
  const apply = (fields: Record<string, unknown>) => {
    const next = toForm(fields);
    const before = drafted.current;
    setForm((old) => Object.fromEntries(KEYS.map((key) => [key, (blank(old[key]) || same(old[key], before[key])) && !blank(next[key]) ? next[key] : old[key]])) as Form);
    drafted.current = next;
    setDraftSig(sigNow.current ?? "");
    setIsTrue(false);
  };
  const draft = useMutation({
    mutationFn: () => {
      drafting.mark(key);
      return ok(client.POST("/api/setup/profile-draft"));
    },
    onSuccess: (found) => {
      queryClient.removeQueries({ queryKey: ["profile-draft"] }); // the one kept on the server is this one now
      queryClient.removeQueries({ queryKey: ["findings"] }); // what we found belongs to the draft before
      if (found.drafted) apply(found.fields);
    },
    onSettled: () => drafting.clear(key),
  });
  // A draft started here and cut off (a reload, the tab closed) still finishes on the server: its result is waited for.
  const [interrupted] = useState(() => drafting.recent(key));
  const asked = useRef(0);
  const serverDraft = useQuery({
    queryKey: ["profile-draft", workspace.id],
    queryFn: async () => {
      try {
        // 204 (no body): none kept yet, the usual answer on a first visit.
        return (await ok(client.GET("/api/setup/profile-draft"))) ?? null;
      } catch (error) {
        if (error instanceof ApiProblem && (error.status === 404 || error.status === 409)) return null; // a seller, or an older server
        throw error;
      }
    },
    enabled: askServer,
    retry: false,
    staleTime: Infinity,
    // None yet, but a draft was cut off here a moment ago: ask again until the server has it (about a minute at most).
    refetchInterval: (q) => (q.state.data === null && interrupted && asked.current < 15 ? 4000 : false),
  });
  useEffect(() => {
    if (!askServer || serverDraft.data === undefined) return;
    if (serverDraft.data === null && interrupted && asked.current < 15) {
      asked.current += 1;
      return;
    }
    drafting.clear(key);
    setAskServer(false);
    const found = serverDraft.data;
    // Never over a draft made here meanwhile, from other sources, or older than the confirmed profile.
    if (!found || draftSig || draft.isPending || draft.data || !sources.data || !draftFits(found.sources_signature, sources.data.sources)) return;
    const reviewed = saved?.reviewed_at ? Date.parse(String(saved.reviewed_at)) : NaN;
    if (reviewed >= Date.parse(found.drafted_at)) return;
    apply(found.fields);
  }, [askServer, serverDraft.data, serverDraft.dataUpdatedAt]); // applied once, when the kept draft arrives
  /** `setup`: the "Looking for" fields belong to What you want; a drafted one is kept only where nothing is saved yet. */
  const save = useMutation({
    mutationFn: (scope: "setup" | "all" = "all") => {
      const text = (key: Text) => form[key].trim();
      const body: Schemas["SenderProfileIn"] = {
            company_name: text("name"), signature_name: text("name"), signature_title: text("signature_title"),
            years: text("years") ? Number(text("years")) : null,
            narrative: text("narrative"), case_studies: lines(form.case_studies), technologies: form.technologies,
            roles_sought: form.roles_sought, location: text("location"), geographic_focus: text("geographic_focus"), notice_period: text("notice_period"),
            overlap_hours: text("overlap_hours"), outreach_goal: text("outreach_goal"),
            industry: text("industry"), mission: text("mission"), value_propositions: lines(form.value_propositions), target_verticals: form.target_verticals,
            style_examples: form.style_examples.map((e) => e.trim()).filter(Boolean),
            ...(rulesOn ? { postal_address: text("postal_address") } : {}),
            ...(form.greeting ? { greeting: form.greeting as "Hi" | "Hello" | "Dear" } : {}),
          }; // prettier-ignore
      if (scope === "setup") {
        const held = toForm(saved ?? {});
        for (const field of LOOKING) if (!blank(held[field])) delete body[field];
      }
      return ok(client.PUT("/api/settings/sender-profile", { body }));
    },
    onSuccess: (confirmed) => {
      setIsTrue(false);
      setBase(form);
      setDraftSig(null);
      store.clear(key);
      // The next step builds from the saved profile: it must not wait for, or miss, a refetch.
      queryClient.setQueryData(["sender"], confirmed);
      for (const name of ["status", "setup"]) void queryClient.invalidateQueries({ queryKey: [name] });
    },
  });
  const set = <K extends keyof Form>(key: K, value: Form[K]) => {
    setForm((old) => ({ ...old, [key]: value }));
    setIsTrue(false); // what was confirmed is not what is there now
    setErrors((old) => ({ ...old, [key]: undefined }));
  };
  /** Fill the form from a checked JSON (a person's own chat assistant): only the keys it gives; nothing is saved or ticked. */
  const fillFrom = (fields: Record<string, unknown>) => {
    const next = toForm(fields);
    setForm((old) => Object.fromEntries(KEYS.map((key) => [key, (key === "name" ? "signature_name" in fields : key in fields) ? next[key] : old[key]])) as Form);
    setIsTrue(false);
    setErrors({});
  };
  /**
   * Fill the form from What we found. A field the person has not changed since the last draft or
   * fill takes the new value; one of the facts found (`found`) is also emptied when the fact was
   * left out there. A field the person edited is kept, unless it is in `changed`: its value on
   * What we found is another one now, so the newer choice wins. Nothing is saved or ticked.
   */
  const fillFound = (fields: Record<string, unknown>, found: readonly (keyof Form)[], changed: readonly (keyof Form)[]) => {
    const next = toForm(fields);
    if (!next.name) next.name = base.name; // never without a name: the one the workspace was made with
    const before = drafted.current;
    setForm(
      (old) =>
        Object.fromEntries(
          KEYS.map((key) => {
            const untouched = blank(old[key]) || same(old[key], before[key]);
            const take = changed.includes(key) || (untouched && (found.includes(key) || !blank(next[key])));
            return [key, take ? next[key] : old[key]];
          }),
        ) as Form,
    );
    drafted.current = next;
    setDraftSig(sigNow.current ?? "");
    setIsTrue(false);
    setErrors({});
    return next;
  };
  /** `keys`: only the fields on screen are checked (setup shows two parts). */
  const check = (keys?: (keyof Form)[]): boolean => {
    const found: Errors = {};
    if (!form.name.trim()) found.name = "Write your name.";
    if (!form.narrative.trim()) found.narrative = "Say what you do, in a few sentences.";
    if (form.years.trim() && !(/^\d{1,2}$/.test(form.years.trim()) && Number(form.years) <= 60)) found.years = "Use a whole number from 0 to 60.";
    for (const key of LINES) if (lines(form[key]).length > 30) found[key] = "At most 30 lines.";
    if (keys) for (const key of Object.keys(found) as (keyof Errors)[]) if (key !== "true" && !keys.includes(key as keyof Form)) delete found[key];
    if (!isTrue) found.true = "Tick this once you have checked every line.";
    setErrors(found);
    return Object.keys(found).length === 0;
  };
  /** Not in the draft, and still empty. */
  const hasDraft = Boolean(draftSig) && draftSig === sig;
  const notFound = (key: keyof Form) => hasDraft && blank(form[key]) && blank(drafted.current[key]);
  const parts = rulesOn ? PARTS.map((part) => (part.id === "you" ? { ...part, keys: [...part.keys, "postal_address" as const] } : part)) : PARTS;
  const setupParts = parts.filter((part) => SETUP.has(part.id));
  // Until the kept draft is known, the form would show example text where the draft will be.
  const waitingForDraft = askServer && (serverDraft.isPending || (serverDraft.data === null && interrupted && asked.current < 15));
  // A draft is being made: started here, or cut off by a reload and still running on the server.
  const beingDrafted = draft.isPending || (interrupted && (!loaded || waitingForDraft));
  return { query, loaded, waitingForDraft, drafting: beingDrafted, fillFound, asForm: toForm, parts, setupParts, hasDraft, changed: !same(form, base), confirmedAt: saved?.reviewed_at as string | undefined, form, set, isTrue, setIsTrue: (v: boolean) => { setIsTrue(v); setErrors((old) => ({ ...old, true: undefined })); }, errors, check, draft, save, notFound, fillFrom }; // prettier-ignore
}
export type SeekerProfileState = ReturnType<typeof useSeekerProfile>;

const NotFound = () => <span className="rounded-md bg-attention-soft px-1.5 py-0.5 text-small font-semibold text-attention">Not in your sources: add it or leave it empty</span>;

/** What the person checks, a part at a time. Every field that is saved is in one of them. */
const PARTS: { id: string; title: string; keys: (keyof Form)[] }[] = [
  { id: "you", title: "You", keys: ["name", "signature_title", "years", "location"] },
  { id: "work", title: "Your work", keys: ["narrative", "case_studies", "technologies"] },
  { id: "looking", title: "Looking for", keys: ["roles_sought", "geographic_focus", "notice_period", "overlap_hours", "outreach_goal"] },
  { id: "more", title: "More", keys: ["industry", "target_verticals", "mission", "value_propositions"] },
];
/** Setup confirms these two; "Looking for" is asked on What you want, the rest is in Settings. */
const SETUP = new Set(["you", "work"]);
/** Your sources cannot say these, so they are never "not found". */
const YOURS = new Set<keyof Form>(["outreach_goal", "postal_address"]);
const VOICE = { id: "voice", title: "How notes sound", keys: ["greeting", "style_examples"] as (keyof Form)[] };
const LABEL: Record<keyof Form, string> = {
  name: "Name", signature_title: "Headline", years: "Years of experience", location: "Where you live now",
  narrative: "What you do", case_studies: "Achievements", technologies: "Skills",
  roles_sought: "Roles you want", geographic_focus: "Where you want to work", notice_period: "Notice period", overlap_hours: "Overlap hours", outreach_goal: "What you want from the note",
  industry: "Your field", target_verticals: "Industries you know or want", mission: "The work you want, in one sentence", value_propositions: "Strengths",
  postal_address: "Postal address", greeting: "Greeting", style_examples: "Notes you have written before",
}; // prettier-ignore

export const OVERLAP_HINT = "Hours your working day overlaps a team's, e.g. 4 hours with UK time";

type TextOptions = { hint?: string; rows?: number; max: number; placeholder?: string; wide?: boolean; numeric?: boolean; autoComplete?: string };
const TEXT: Partial<Record<Text, TextOptions>> = {
  name: { max: 200, autoComplete: "name" },
  signature_title: { max: 200, placeholder: "e.g. Backend engineer who builds data pipelines" },
  years: { max: 2, numeric: true },
  location: { max: 200, placeholder: "City, country" },
  postal_address: { max: 500, wide: true, hint: "Country rules are on, and some countries' footers print it." },
  narrative: { max: 8000, rows: 4, wide: true },
  case_studies: { max: 6000, rows: 4, wide: true, hint: "One per line. Only what you can show." },
  geographic_focus: { max: 500, placeholder: "e.g. Remote, or a city", wide: true },
  notice_period: { max: 200, placeholder: "e.g. 30 days" },
  overlap_hours: { max: 200, placeholder: "e.g. 4 hours with Europe", hint: OVERLAP_HINT },
  outreach_goal: { max: 500, rows: 1, placeholder: "e.g. a short call with the engineering team", wide: true, hint: "The note ends by asking for this." },
  industry: { max: 200, rows: 1, placeholder: "e.g. payments infrastructure", wide: true },
  mission: { max: 1000, rows: 1, wide: true },
  value_propositions: { max: 6000, rows: 3, wide: true, hint: "One per line." },
};
const TAG: Partial<Record<Tags, { max: number; placeholder?: string }>> = {
  technologies: { max: 30, placeholder: "e.g. Go, PostgreSQL" },
  roles_sought: { max: 10, placeholder: "e.g. Backend Engineer" },
  target_verticals: { max: 30 },
};

/** As tall as its text, so nothing the person confirms is hidden inside a box. */
const rowsFor = (text: string, least: number) => Math.max(least, text.split("\n").reduce((n, line) => n + Math.max(1, Math.ceil(line.length / 90)), 0));

function Fields({ p, keys, chip }: { p: SeekerProfileState; keys: (keyof Form)[]; chip?: (key: keyof Form) => ReactNode }) {
  return (
    <div className="grid gap-x-4 gap-y-3 md:grid-cols-2">
      {keys.map((key) => {
        const badge = !YOURS.has(key) && p.notFound(key) ? <NotFound /> : chip?.(key);
        const tag = TAG[key as Tags];
        if (key === "roles_sought")
          return (
            <FormField key={key} label={LABEL[key]} badge={badge} className="md:col-span-2">
              {(field) => <PickMany {...field} value={p.form.roles_sought} max={10} groups={roleGroups({ signature_title: p.form.signature_title })} placeholder="Search roles, or type your own" onChange={(value) => p.set("roles_sought", value)} />}
            </FormField>
          );
        if (tag)
          return (
            <FormField key={key} label={LABEL[key]} badge={badge} className="md:col-span-2">
              {(field) => <TagInput {...field} value={p.form[key as Tags]} {...tag} onChange={(value) => p.set(key as Tags, value)} />}
            </FormField>
          );
        const name = key as Text;
        const o = TEXT[name]!;
        return (
          <FormField key={key} label={LABEL[key]} hint={o.hint} error={p.errors[name as keyof Errors]} badge={badge} className={o.wide ? "md:col-span-2" : undefined}>
            {(field: FieldProps) => {
              const shared = { ...field, value: p.form[name], maxLength: o.max, placeholder: o.placeholder, className: cx("!min-h-10 [field-sizing:content]", field["aria-invalid"] && "border-error") };
              return o.rows ? (
                <Textarea {...shared} rows={rowsFor(p.form[name], o.rows)} onChange={(event) => p.set(name, event.target.value)} />
              ) : (
                <Input {...shared} className={cx(field["aria-invalid"] && "border-error")} inputMode={o.numeric ? "numeric" : undefined} autoComplete={o.autoComplete} onChange={(event) => p.set(name, event.target.value)} />
              );
            }}
          </FormField>
        );
      })}
    </div>
  );
}

/** "Everything here is true": it can be ticked once every part was on the screen. */
function Confirm({ p, read, of }: { p: SeekerProfileState; read: number; of: number }) {
  const all = read >= of;
  return (
    <div className="min-w-0">
      <label className={cx("flex w-fit items-center gap-2.5 pointer-coarse:min-h-11", all ? "cursor-pointer" : "text-muted")}>
        <input type="checkbox" checked={p.isTrue} disabled={!all} aria-invalid={p.errors.true ? true : undefined} aria-describedby="true-about" onChange={(event) => p.setIsTrue(event.target.checked)} className="size-5 shrink-0 accent-[var(--primary)]" />
        <span className={cx("text-body font-semibold", all ? "text-ink" : "text-ink-2")}>Everything here is true</span>
      </label>
      <p id="true-about" className={cx("mt-0.5 pl-7.5 text-small", p.errors.true ? "font-medium text-error" : "text-muted")}>
        {p.errors.true ?? (all ? `${read} of ${of} parts read` : `${read} of ${of} parts read. Read both to tick this.`)}
      </p>
    </div>
  );
}

/** The part that holds the first thing to correct, or -1. */
const wrongPart = (p: SeekerProfileState, parts = p.parts) => parts.findIndex((part) => part.keys.some((key) => p.errors[key as keyof Errors]));

/** Setup: the two parts one at a time, then the confirmation. */
export function ProfileForm({ p, saveLabel, onSaved, footer, chip }: { p: SeekerProfileState; saveLabel: string; onSaved?: () => void; footer?: ReactNode; /** Beside a field's label: where its value came from. */ chip?: (key: ProfileKey) => ReactNode }) {
  const parts = p.setupParts;
  const [at, setAt] = useState(0);
  const [shown, setShown] = useState<Set<number>>(new Set([0]));
  const box = useRef<HTMLFormElement>(null);
  const part = parts[at]!;
  const last = at === parts.length - 1;
  const open = (n: number) => {
    setAt(n);
    setShown((old) => new Set(old).add(n));
    window.setTimeout(() => box.current?.querySelector<HTMLElement>("[data-part-title]")?.focus(), 0);
  };
  const wrong = wrongPart(p, parts);
  useEffect(() => {
    if (wrong < 0) return;
    setAt(wrong);
    window.setTimeout(() => box.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus(), 0);
  }, [wrong]);
  if (p.query.isError) return <Problem error={p.query.error} />;
  if (p.query.isPending || !p.loaded) return <Skeleton rows={6} />;
  if (p.waitingForDraft)
    return (
      <div className="card p-4" data-testid="draft-loading">
        <p role="status" className="mb-3 text-small text-muted">
          Loading your draft…
        </p>
        <Skeleton rows={5} />
      </div>
    );
  return (
    <form
      ref={box}
      noValidate
      className="card"
      // Enter in a box does not move to the next part or save: only the buttons do.
      onKeyDown={(event) => {
        if (event.key === "Enter" && event.target instanceof HTMLInputElement && event.target.type !== "checkbox") event.preventDefault();
      }}
      onSubmit={(event) => {
        event.preventDefault();
        if (!last) open(at + 1);
        else if (p.check(parts.flatMap((x) => x.keys))) p.save.mutate("setup", { onSuccess: onSaved });
      }}
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-4 py-3">
        <h2 data-part-title tabIndex={-1} className="text-heading font-semibold text-ink outline-none">
          Check: {part.title}
        </h2>
        <ol aria-label="Parts of your profile" className="ml-auto flex gap-1">
          {parts.map((x, n) => (
            <li key={x.id}>
              <button type="button" aria-current={n === at ? "step" : undefined} aria-label={x.title} title={x.title} onClick={() => open(n)} className={cx("flex size-7 items-center justify-center rounded-lg text-small font-semibold pointer-coarse:size-11", n === at ? "bg-primary-soft text-primary-on-soft" : "text-muted hover:bg-surface-2")}>
                {shown.has(n) && n !== at ? <Check className="size-4 text-good" aria-hidden /> : n + 1}
              </button>
            </li>
          ))}
        </ol>
        <span className="tnum text-small text-muted">
          {at + 1} of {parts.length}
        </span>
      </div>
      <div key={part.id} className="p-4">
        <Fields p={p} keys={part.keys} chip={chip} />
      </div>
      <div className="flex flex-wrap items-center gap-3 border-t border-line px-4 py-3">
        {at > 0 ? (
          <Button variant="secondary" onClick={() => open(at - 1)}>
            Back
          </Button>
        ) : (
          footer
        )}
        {last && <Confirm p={p} read={shown.size} of={parts.length} />}
        <Button type="submit" busy={p.save.isPending} disabled={last && shown.size < parts.length} className="ml-auto">
          {last ? saveLabel : `Looks right, next: ${parts[at + 1]!.title}`}
        </Button>
        <Problem error={p.save.error} className="basis-full" />
        {last && <p className="basis-full text-small text-muted">Saving confirms both parts. Next you say what jobs you want. Your field, strengths and how your notes sound can be added later in Settings → Your profile.</p>}
      </div>
    </form>
  );
}

const shownValue = (value: string | string[]) => (Array.isArray(value) ? value.filter((v) => v.trim()).join("\n\n") : value.trim());

/** Every value in full, as text. */
function Values({ p, keys }: { p: SeekerProfileState; keys: (keyof Form)[] }) {
  return (
    <dl className="grid gap-x-4 gap-y-2 text-body md:grid-cols-[180px_minmax(0,1fr)]">
      {keys.map((key) => {
        const value = key === "greeting" ? `${p.form.greeting || "Hi"} Jane,` : (TAGS as readonly string[]).includes(key) && key !== "style_examples" ? p.form[key as Tags].join(", ") : shownValue(p.form[key]);
        return (
          <div key={key} className="contents">
            <dt className="text-small text-muted md:pt-px">{LABEL[key]}</dt>
            <dd className="whitespace-pre-line text-ink-2 [overflow-wrap:anywhere] max-md:mb-1">{value || <span className="text-faint">Empty</span>}</dd>
          </div>
        );
      })}
    </dl>
  );
}

/** Settings: each part as text, opened to change it. The confirmation comes back with the first change. */
export function ProfileParts({ p, onSaved }: { p: SeekerProfileState; onSaved: () => void }) {
  const [opened, setOpened] = useState<Set<string>>(new Set());
  const box = useRef<HTMLFormElement>(null);
  // A part with a field that was not found, or with a mistake, opens and stays open.
  const must = p.parts.filter((part) => part.keys.some((key) => p.errors[key as keyof Errors] || (!YOURS.has(key) && p.notFound(key)))).map((part) => part.id);
  const mustKey = must.join();
  useEffect(() => {
    if (mustKey) setOpened((old) => new Set([...old, ...mustKey.split(",")]));
  }, [mustKey]);
  if (p.query.isPending) return <Skeleton rows={8} />;
  if (p.query.isError) return <Problem error={p.query.error} />;
  const saving = p.changed || !p.confirmedAt;
  return (
    <form
      ref={box}
      noValidate
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (p.check())
          p.save.mutate("all", {
            onSuccess: () => {
              setOpened(new Set());
              onSaved();
            },
          });
        else window.setTimeout(() => box.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus(), 50);
      }}
    >
      {[...p.parts, VOICE].map((part) => {
        const open = opened.has(part.id);
        const stays = must.includes(part.id);
        return (
          <section key={part.id} aria-labelledby={`part-${part.id}`} className="card">
            <div className="flex items-center gap-3 px-4 pt-3">
              <h2 id={`part-${part.id}`} className="flex-1 text-heading font-semibold text-ink">
                {part.title}
              </h2>
              <Button
                variant="ghost"
                size="sm"
                aria-expanded={open}
                aria-label={open ? `Close ${part.title}` : `Change ${part.title}`}
                disabled={stays}
                onClick={() =>
                  setOpened((old) => {
                    const next = new Set(old);
                    if (!next.delete(part.id)) next.add(part.id);
                    return next;
                  })
                }
              >
                {open ? "Close" : "Change"} <ChevronDown className={cx("size-4 transition-transform", open && "rotate-180")} aria-hidden />
              </Button>
            </div>
            <div className="px-4 pt-1 pb-4">{!open ? <Values p={p} keys={part.keys} /> : part.id === "voice" ? <Voice p={p} /> : <Fields p={p} keys={part.keys} />}</div>
          </section>
        );
      })}
      {saving && (
        <div className="card sticky bottom-0 z-10 flex flex-wrap items-center gap-3 px-4 py-3">
          <Confirm p={p} read={p.parts.length} of={p.parts.length} />
          <Button type="submit" busy={p.save.isPending} className="ml-auto">
            Save my profile
          </Button>
          <Problem error={p.save.error} className="basis-full" />
        </div>
      )}
    </form>
  );
}

const PAST_NOTES = [0, 1, 2, 3];

/** How the notes open, and notes the person has written before, read for tone. */
function Voice({ p }: { p: SeekerProfileState }) {
  const examples = p.form.style_examples;
  return (
    <div className="space-y-3">
      <FormField label={LABEL.greeting} className="max-w-sm">
        {(field) => (
          <Select {...field} value={p.form.greeting || "Hi"} onChange={(event) => p.set("greeting", event.target.value)}>
            <option value="Hi">Hi Jane,</option>
            <option value="Hello">Hello Jane,</option>
            <option value="Dear">Dear Jane,</option>
          </Select>
        )}
      </FormField>
      <fieldset className="min-w-0">
        <legend className="text-small font-semibold text-ink">{LABEL.style_examples}</legend>
        <p className="text-small text-muted">Optional. Read for tone, never copied.</p>
        <div className="mt-2 grid gap-3 md:grid-cols-2">
          {PAST_NOTES.map((i) => (
            <Textarea
              key={i}
              rows={3}
              aria-label={`Past note ${i + 1}`}
              placeholder={`Past note ${i + 1}`}
              value={examples[i] ?? ""}
              className="[field-sizing:content]"
              onChange={(event) => p.set("style_examples", PAST_NOTES.map((j) => (j === i ? event.target.value : (examples[j] ?? ""))))}
            />
          ))}
        </div>
      </fieldset>
    </div>
  );
}

/** Drafting: the button for it, that it runs, or why it did not work. `ready` is whether two sources count. */
export function DraftNote({ p, ready, onDraft }: { p: SeekerProfileState; ready: boolean; /** After a draft is started (setup: What we found opens). */ onDraft?: () => void }) {
  const why = whyNot(p);
  const button = (label: string) => (
    <Button
      variant="secondary"
      size="sm"
      busy={p.draft.isPending}
      disabled={!ready}
      onClick={() => {
        p.draft.mutate();
        onDraft?.();
      }}
    >
      <Sparkles className="size-4" aria-hidden /> {label}
    </Button>
  );
  if (p.draft.isPending)
    return (
      <Callout tone="working" title="Drafting your profile" icon={<FileSearch className="size-5 text-working" aria-hidden />}>
        <p role="status">We are reading your sources. This can take a minute; the form opens here when it is ready.</p>
      </Callout>
    );
  if (why)
    return (
      <Callout tone="attention" title="No draft this time" action={p.draft.data?.reason === "daily_limit" || p.draft.data?.reason === "no_model" ? undefined : button("Try again")} className="max-sm:flex-col">
        <p role="status">{why}</p>
      </Callout>
    );
  if (p.hasDraft)
    return (
      <div className="flex flex-wrap items-center gap-3 text-small text-muted">
        <p role="status">We drafted this from your sources. Correct anything that is wrong.</p>
        {button("Draft again")}
      </div>
    );
  return (
    <div className="flex flex-wrap items-center gap-3 text-small text-muted">
      {p.confirmedAt && (
        <span className="inline-flex items-center gap-1.5 font-semibold text-good">
          <Check className="size-4" aria-hidden /> Confirmed {day(p.confirmedAt)}
        </span>
      )}
      {button(p.confirmedAt ? "Draft again" : "Draft my profile")}
    </div>
  );
}

/** Fill the profile with the person's own chat assistant: a prompt to copy, then its JSON uploaded or pasted. Fills the form only. */
export function OwnAssistant({ p }: { p: SeekerProfileState }) {
  const [copied, setCopied] = useState(false);
  const [pasted, setPasted] = useState("");
  const [result, setResult] = useState<ReadJson | null>(null);
  const use = (text: string) => {
    const read = readProfileJson(text);
    setResult(read);
    if (!Object.keys(read.errors).length) p.fillFrom(read.fields);
  };
  const filled = result && !Object.keys(result.errors).length ? Object.keys(result.fields).length : null;
  return (
    <details className="card group" data-testid="own-assistant">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-body font-semibold text-ink">
        <ChevronDown className="size-4 -rotate-90 text-muted transition-transform group-open:rotate-0" aria-hidden /> Use your own chat assistant
        <span className="font-normal text-muted max-sm:hidden">ChatGPT, Claude or Gemini fills it; you check it</span>
      </summary>
      <div className="space-y-3 border-t border-line px-4 py-3 text-small text-ink-2">
        <p>1. Copy this prompt into your assistant, then paste your résumé or LinkedIn text there. It answers with JSON.</p>
        <pre className="max-h-40 overflow-auto rounded-control border border-line bg-surface-2 p-2 font-mono text-small whitespace-pre-wrap text-ink-2">{PROFILE_PROMPT}</pre>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => {
            void navigator.clipboard?.writeText(PROFILE_PROMPT);
            setCopied(true);
          }}
        >
          {copied ? <Check className="size-4" aria-hidden /> : null} {copied ? "Copied" : "Copy the prompt"}
        </Button>
        <p>2. Bring its answer back. It fills the form below for you to check; nothing is saved until you save.</p>
        <div className="flex flex-wrap items-center gap-3">
          <label className="cursor-pointer font-semibold text-primary hover:underline">
            Upload JSON
            <input
              type="file"
              accept=".json,application/json"
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (!file) return;
                if (file.size > MAX_JSON_BYTES) return setResult({ fields: {}, ignored: [], errors: { _: "This file is larger than 100 KB. A profile is much smaller." } });
                void file.text().then(use);
              }}
            />
          </label>
        </div>
        <FormField label="Paste JSON">{(field) => <Textarea {...field} rows={3} value={pasted} maxLength={MAX_JSON_BYTES} placeholder='{"signature_name": "…"}' onChange={(event) => setPasted(event.target.value)} />}</FormField>
        <Button variant="secondary" size="sm" disabled={!pasted.trim()} onClick={() => use(pasted)}>
          Fill the form
        </Button>
        {result && Object.keys(result.errors).length > 0 && (
          <div role="alert" className="text-error">
            Nothing was filled.{" "}
            {Object.entries(result.errors)
              .map(([key, why]) => (key === "_" ? why : `${key}: ${why}.`))
              .join(" ")}
          </div>
        )}
        {filled !== null && (
          <p role="status" className="font-semibold text-good">
            Filled {filled} {filled === 1 ? "field" : "fields"}. Check each part, then save.
            {result!.ignored.length > 0 && <span className="font-normal text-muted"> Left out, not part of a profile: {result!.ignored.join(", ")}.</span>}
          </p>
        )}
      </div>
    </details>
  );
}

