/**
 * A job seeker's profile: drafted by a model from their sources, checked and confirmed by them.
 * Nothing is kept until they save, and saving is the confirmation. Setup and Settings share it.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleUser, Compass, FileSearch, Hammer, ListPlus, PenLine, Sparkles } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { client, ok } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { lines, when } from "../../../lib/format";
import { Button, Callout, Input, Problem, Select, Skeleton, Textarea } from "../../../ui/core";
import { Section } from "../../../ui/sections";
import { FormField, TagInput, type FieldProps } from "./fields";

type Text = "name" | "signature_title" | "years" | "narrative" | "case_studies" | "location" | "geographic_focus" | "notice_period" | "overlap_hours" | "outreach_goal" | "industry" | "mission" | "value_propositions" | "greeting";
type Tags = "technologies" | "roles_sought" | "target_verticals" | "style_examples";
type Form = Record<Text, string> & Record<Tags, string[]>;

const EMPTY: Form = {
  name: "", signature_title: "", years: "", narrative: "", case_studies: "", location: "", geographic_focus: "", notice_period: "", overlap_hours: "", outreach_goal: "", industry: "", mission: "", value_propositions: "", greeting: "",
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

const WHY: Record<string, string> = {
  no_model: "Drafting is not available right now.",
  daily_limit: "Your profile was already drafted five times in the last day. You can draft it again tomorrow.",
  model_failed: "The draft did not work this time.",
};
/** Why there is no draft, in plain words, or null. */
export const whyNot = (p: SeekerProfileState) => (p.draft.data && !p.draft.data.drafted ? (WHY[p.draft.data.reason ?? ""] ?? WHY.model_failed!) : null);

type Errors = Partial<Record<"name" | "narrative" | "years" | "case_studies" | "value_propositions" | "true", string>>;

/** Keep this above the steps, so going back to add a source does not lose what was typed. */
export function useSeekerProfile() {
  const queryClient = useQueryClient();
  const { workspace } = useCurrent();
  const query = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")) });
  const saved = query.data as Record<string, unknown> | undefined;
  const [form, setForm] = useState<Form>(EMPTY);
  const [isTrue, setIsTrue] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  // What the last draft put in: replaced by a newer draft while the person has not changed it.
  const drafted = useRef<Form>(EMPTY);
  const loaded = useRef(false);
  useEffect(() => {
    if (!saved || loaded.current) return;
    loaded.current = true;
    const form = toForm(saved);
    setForm({ ...form, name: form.name || workspace.name });
  }, [saved, workspace.name]);

  const draft = useMutation({
    mutationFn: () => ok(client.POST("/api/setup/profile-draft")),
    onSuccess: (found) => {
      if (!found.drafted) return;
      const next = toForm(found.fields);
      const before = drafted.current;
      setForm((old) => Object.fromEntries(KEYS.map((key) => [key, (blank(old[key]) || same(old[key], before[key])) && !blank(next[key]) ? next[key] : old[key]])) as Form);
      drafted.current = next;
      setIsTrue(false);
    },
  });
  const save = useMutation({
    mutationFn: () => {
      const text = (key: Text) => form[key].trim();
      return ok(
        client.PUT("/api/settings/sender-profile", {
          body: {
            company_name: text("name"), signature_name: text("name"), signature_title: text("signature_title"),
            years: text("years") ? Number(text("years")) : null,
            narrative: text("narrative"), case_studies: lines(form.case_studies), technologies: form.technologies,
            roles_sought: form.roles_sought, location: text("location"), geographic_focus: text("geographic_focus"), notice_period: text("notice_period"),
            overlap_hours: text("overlap_hours"), outreach_goal: text("outreach_goal"),
            industry: text("industry"), mission: text("mission"), value_propositions: lines(form.value_propositions), target_verticals: form.target_verticals,
            style_examples: form.style_examples.map((e) => e.trim()).filter(Boolean),
            ...(form.greeting ? { greeting: form.greeting as "Hi" | "Hello" | "Dear" } : {}),
          }, // prettier-ignore
        }),
      );
    },
    onSuccess: () => {
      setIsTrue(false);
      for (const key of ["sender", "status", "setup"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  const set = <K extends keyof Form>(key: K, value: Form[K]) => {
    setForm((old) => ({ ...old, [key]: value }));
    setErrors((old) => ({ ...old, [key]: undefined }));
  };
  const check = (): boolean => {
    const found: Errors = {};
    if (!form.name.trim()) found.name = "Write your name.";
    if (!form.narrative.trim()) found.narrative = "Say what you do, in a few sentences.";
    if (form.years.trim() && !(/^\d{1,2}$/.test(form.years.trim()) && Number(form.years) <= 60)) found.years = "Use a whole number from 0 to 60.";
    for (const key of LINES) if (lines(form[key]).length > 30) found[key] = "At most 30 lines.";
    if (!isTrue) found.true = "Tick this once you have checked every line.";
    setErrors(found);
    return Object.keys(found).length === 0;
  };
  /** Not in the draft, and still empty. */
  const notFound = (key: keyof Form) => Boolean(draft.data?.drafted) && blank(form[key]) && blank(drafted.current[key]);
  return { query, confirmedAt: saved?.reviewed_at as string | undefined, form, set, isTrue, setIsTrue: (v: boolean) => { setIsTrue(v); setErrors((old) => ({ ...old, true: undefined })); }, errors, check, draft, save, notFound }; // prettier-ignore
}
export type SeekerProfileState = ReturnType<typeof useSeekerProfile>;

const NotFound = () => <span className="inline-flex items-center gap-1.5 rounded-lg bg-attention-soft px-2 py-0.5 text-body font-medium text-attention">Not found in your sources</span>;

/** The form and its confirmation. `footer` holds what sits beside the save button; `voice` adds how the notes sound (Settings). */
export function ProfileForm({ p, saveLabel, onSaved, footer, voice }: { p: SeekerProfileState; saveLabel: string; onSaved?: () => void; footer?: ReactNode; voice?: boolean }) {
  const box = useRef<HTMLFormElement>(null);
  const text = (key: Text, label: string, options: { hint?: string; rows?: number; max: number; placeholder?: string; className?: string; error?: string; numeric?: boolean; autoComplete?: string }) => (
    <FormField label={label} hint={options.hint} error={options.error} badge={key !== "outreach_goal" && p.notFound(key) ? <NotFound /> : undefined} className={options.className}>
      {(field: FieldProps) => {
        const shared = { ...field, value: p.form[key], maxLength: options.max, placeholder: options.placeholder, className: field["aria-invalid"] && "border-error" };
        return options.rows ? (
          <Textarea {...shared} rows={options.rows} onChange={(event) => p.set(key, event.target.value)} />
        ) : (
          <Input {...shared} inputMode={options.numeric ? "numeric" : undefined} autoComplete={options.autoComplete} onChange={(event) => p.set(key, event.target.value)} />
        );
      }}
    </FormField>
  );
  const tags = (key: Tags, label: string, options: { hint?: string; max: number; placeholder?: string; className?: string }) => (
    <FormField label={label} hint={options.hint} badge={p.notFound(key) ? <NotFound /> : undefined} className={options.className}>
      {(field) => <TagInput {...field} value={p.form[key]} max={options.max} placeholder={options.placeholder} onChange={(value) => p.set(key, value)} />}
    </FormField>
  );
  const grid = "grid gap-5 md:grid-cols-2";
  if (p.query.isPending) return <Skeleton rows={8} />;
  if (p.query.isError) return <Problem error={p.query.error} />;
  return (
    <form
      ref={box}
      noValidate
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (p.check()) p.save.mutate(undefined, { onSuccess: onSaved });
        else window.setTimeout(() => box.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus(), 0);
      }}
    >
      <Section id="you" title="You" icon={<CircleUser className="size-5" />} defaultOpen>
        <div className={grid}>
          {text("name", "Name", { max: 200, error: p.errors.name, autoComplete: "name", hint: "Signs every note." })}
          {text("signature_title", "Headline", { max: 200, placeholder: "Senior Backend Engineer", hint: "Optional. Goes under your name." })}
          {text("years", "Years of experience", { max: 2, error: p.errors.years, numeric: true })}
          {text("location", "Where you live now", { max: 200, placeholder: "Pune, India", hint: "A note may say where you are only from this." })}
        </div>
      </Section>
      <Section id="work" title="Your work" icon={<Hammer className="size-5" />} defaultOpen>
        <div className="space-y-5">
          {text("narrative", "What you do", { max: 8000, rows: 5, error: p.errors.narrative, hint: "Three to five plain sentences." })}
          {text("case_studies", "Achievements", { max: 6000, rows: 5, error: p.errors.case_studies, hint: "One per line. Only what you can show." })}
          {tags("technologies", "Skills", { max: 30, placeholder: "Go, PostgreSQL", hint: "Press Enter after each one." })}
        </div>
      </Section>
      <Section id="looking" title="What you are looking for" icon={<Compass className="size-5" />} defaultOpen>
        <div className={grid}>
          {tags("roles_sought", "Roles you want", { max: 10, placeholder: "Backend Engineer", hint: "Press Enter after each one.", className: "md:col-span-2" })}
          {text("geographic_focus", "Where you want to work", { max: 500, placeholder: "Remote, or Bengaluru", className: "md:col-span-2" })}
          {text("notice_period", "Notice period", { max: 200, placeholder: "30 days" })}
          {text("overlap_hours", "Overlap hours", { max: 200, placeholder: "4 hours with Europe", hint: "Hours you can share with a team elsewhere." })}
          {text("outreach_goal", "What you want from the note", { max: 500, rows: 2, className: "md:col-span-2", placeholder: "A short call with the engineering team", hint: "The note ends by asking for this. Your sources cannot say it, so you do." })}
        </div>
      </Section>
      <Section id="more" title="More that notes may use" icon={<ListPlus className="size-5" />} defaultOpen>
        <div className={grid}>
          {text("industry", "Your field", { max: 200, placeholder: "Payments infrastructure" })}
          {tags("target_verticals", "Industries you know or want", { max: 30 })}
          {text("mission", "The work you want, in one sentence", { max: 1000, className: "md:col-span-2" })}
          {text("value_propositions", "Strengths", { max: 6000, rows: 4, error: p.errors.value_propositions, className: "md:col-span-2", hint: "One per line." })}
        </div>
      </Section>
      {voice && <Voice p={p} />}
      <div className="card space-y-4 p-5">
        <div>
          <label className="flex w-fit cursor-pointer items-start gap-3">
            <input
              type="checkbox"
              checked={p.isTrue}
              aria-invalid={p.errors.true ? true : undefined}
              aria-describedby="true-about"
              onChange={(event) => p.setIsTrue(event.target.checked)}
              className="mt-0.5 size-5 shrink-0 accent-[var(--primary)]"
            />
            <span className="text-body font-semibold text-ink">Everything here is true</span>
          </label>
          <p id="true-about" className={p.errors.true ? "mt-1 pl-8 text-body font-medium text-error" : "mt-1 pl-8 text-body text-muted"}>
            {p.errors.true ?? "Saving confirms your profile. Notes will quote it under your name."}
          </p>
        </div>
        <Problem error={p.save.error} className="!text-body" />
        <div className="flex flex-wrap items-center justify-between gap-3">
          {footer}
          <Button type="submit" size="lg" busy={p.save.isPending} className="max-sm:w-full sm:ml-auto">
            {saveLabel}
          </Button>
        </div>
      </div>
    </form>
  );
}

const PAST_NOTES = [0, 1, 2, 3];

/** How the notes open, and notes the person has written before, read for tone. */
function Voice({ p }: { p: SeekerProfileState }) {
  const examples = p.form.style_examples;
  return (
    <Section id="voice" title="How you write" icon={<PenLine className="size-5" />} defaultOpen>
      <div className="space-y-5">
        <FormField label="Greeting" hint="Every note opens the same way." className="max-w-sm">
          {(field) => (
            <Select {...field} value={p.form.greeting || "Hi"} onChange={(event) => p.set("greeting", event.target.value)}>
              <option value="Hi">Hi Jane,</option>
              <option value="Hello">Hello Jane,</option>
              <option value="Dear">Dear Jane,</option>
            </Select>
          )}
        </FormField>
        <fieldset className="min-w-0">
          <legend className="text-body font-semibold text-ink">Notes you have written before</legend>
          <p className="mt-0.5 text-body text-muted">Optional, up to four. They are read for tone and never copied. What you change in Notes ready teaches more.</p>
          <div className="mt-2 grid gap-3 md:grid-cols-2">
            {PAST_NOTES.map((i) => (
              <Textarea
                key={i}
                rows={5}
                aria-label={`Past note ${i + 1}`}
                placeholder={`Past note ${i + 1}`}
                value={examples[i] ?? ""}
                onChange={(event) => p.set("style_examples", PAST_NOTES.map((j) => (j === i ? event.target.value : (examples[j] ?? ""))))}
              />
            ))}
          </div>
        </fieldset>
      </div>
    </Section>
  );
}

/** Where the form's words came from, and the button to draft (again). `ready` is whether two sources count. */
export function DraftNote({ p, ready }: { p: SeekerProfileState; ready: boolean }) {
  const why = whyNot(p);
  const button = (label: string) => (
    <Button variant="secondary" busy={p.draft.isPending} disabled={!ready} onClick={() => p.draft.mutate()}>
      <Sparkles className="size-4" aria-hidden /> {label}
    </Button>
  );
  if (p.draft.isPending)
    return (
      <Callout tone="working" title="Drafting your profile" icon={<FileSearch className="size-5 text-working" aria-hidden />}>
        <p role="status">A model is reading what you added. This can take a minute.</p>
      </Callout>
    );
  if (p.draft.error || why)
    return (
      <Callout tone="attention" title="No draft, so fill this in yourself" action={p.draft.data?.reason === "daily_limit" ? undefined : button("Try again")} className="max-sm:flex-col">
        <p role="status">{why ?? p.draft.error?.message} You can write each part by hand and save it the same way.</p>
      </Callout>
    );
  if (p.draft.data?.drafted)
    return (
      <Callout title="A model drafted this from your sources" className="max-sm:flex-col">
        <p role="status">Check every line and correct what is wrong, because notes will quote it. Nothing is saved until you press Save.</p>
      </Callout>
    );
  return (
    <Callout tone={p.confirmedAt ? "good" : "primary"} title={p.confirmedAt ? `Confirmed ${when(p.confirmedAt)}` : "Start from a draft"} action={button(p.confirmedAt ? "Draft again" : "Draft my profile")} className="max-sm:flex-col">
      {p.confirmedAt ? "Saving again confirms it again. A new draft fills only the empty parts." : "A model can read your sources and fill this in. You check every line before it is saved."}
    </Callout>
  );
}
