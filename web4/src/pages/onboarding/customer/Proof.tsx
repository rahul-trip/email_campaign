/**
 * Customer step 3, Proof & CTA: which proof the emails quote, what they ask for, the tone, who signs,
 * and the opt-out rules. A live preview shows the shape of an email from these choices.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CalendarClock, Lock, PlayCircle, Upload, UserSearch, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ApiProblem, client, ok } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { Block, Button, buttonClass } from "../../../ui/core";
import { Field, Input, Segmented, Switch } from "../../../ui/form";
import { Notice } from "../../../ui/Notice";
import { str, strs, useProfile, useSaveProfile, type Profile } from "../api";
import { focusFirstInvalid, SaveError, StepFooter, StepTitle } from "../Frame";
import { Facet, NotePreview, ProofPicker } from "../Parts";
import { useDraft } from "../store";

const ASKS: { id: string; title: string; goal: string; ask: string; icon: LucideIcon }[] = [
  { id: "call", title: "A 15-minute call", goal: "a 15-minute call to see if it fits", ask: "Would you be open to a 15-minute call next week to see if the same approach fits?", icon: CalendarClock },
  { id: "person", title: "Reply with the right person", goal: "a reply pointing to the right person", ask: "If this is not yours to decide, who is the right person to ask?", icon: UserSearch },
  { id: "demo", title: "A short demo video link", goal: "permission to send a short demo video", ask: "Would it help if I sent a two-minute demo video?", icon: PlayCircle },
];
const TONES = [
  { value: "plain", label: "Plain & direct", greeting: "Hi" },
  { value: "warm", label: "Warm", greeting: "Hello" },
  { value: "formal", label: "Formal", greeting: "Dear" },
] as const;
type Tone = (typeof TONES)[number]["value"];

type D = { picked: string[]; own: string[]; ask: string; other: string; tone: Tone; name: string; title: string };

const toneOf = (g: string): Tone => (g === "Dear" ? "formal" : g === "Hello" ? "warm" : "plain");
const askOf = (goal: string) => ASKS.find((a) => a.goal === goal)?.id ?? (goal ? "other" : "");

function initial(p: Profile, account: string): D {
  const proof = strs(p.case_studies);
  return { picked: proof.slice(0, 1), own: [], ask: askOf(str(p.outreach_goal)), other: ASKS.some((a) => a.goal === str(p.outreach_goal)) ? "" : str(p.outreach_goal), tone: toneOf(str(p.greeting)), name: str(p.signature_name) || account, title: str(p.signature_title) };
}

export function Proof({ go, rail }: { go: (n: number) => void; rail: (node: React.ReactNode) => void }) {
  const profile = useProfile();
  if (profile.isPending)
    return (
      <>
        <StepTitle title="Proof & CTA" />
        <Block className="h-72" />
      </>
    );
  if (profile.isError) return <Notice tone="error" title="We could not load your profile" action={<Button size="sm" onClick={() => void profile.refetch()}>Try again</Button>}>Nothing was lost.</Notice>;
  return <Form profile={profile.data} go={go} rail={rail} />;
}

function Form({ profile, go, rail }: { profile: Profile; go: (n: number) => void; rail: (node: React.ReactNode) => void }) {
  const { workspace, me } = useCurrent();
  const [d, set] = useDraft<D>(`ob.proof.${workspace.id}`, initial(profile, me.user.name ?? ""));
  const save = useSaveProfile();
  const box = useRef<HTMLFormElement>(null);
  const [errors, setErrors] = useState<{ ask?: string; name?: string }>({});
  const [fail, setFail] = useState<string | null>(null);
  const saved = strs(profile.case_studies);
  const items = [...saved, ...d.own.filter((o) => !saved.includes(o))];
  const askText = d.ask === "other" ? d.other.trim() : (ASKS.find((a) => a.id === d.ask)?.goal ?? "");
  const greeting = TONES.find((t) => t.value === d.tone)!.greeting;

  useEffect(() => {
    const ask = ASKS.find((a) => a.id === d.ask)?.ask ?? (d.other.trim() ? `Would you be open to ${d.other.trim()}?` : "");
    rail(
      <NotePreview
        title="How an email will sound"
        to="A decision-maker (sample recipient)"
        subject="A quick question about how you handle this today"
        greeting={greeting}
        name="Dana"
        opener={`I noticed what ${str(profile.company_name) || "your company"}'s customers have in common with you.`}
        proof={d.picked}
        ask={ask}
        signoff={`Best, ${d.name || "your name"}${str(profile.company_name) ? ` · ${str(profile.company_name)}` : ""}`}
        tail="Not relevant? Reply “no” and I won't write again."
      />,
    );
  }, [d, greeting, profile.company_name, rail]);

  const next = (e: React.FormEvent) => {
    e.preventDefault();
    const found: typeof errors = {};
    if (!askText) found.ask = "Choose what the email asks for, or write your own.";
    if (!d.name.trim()) found.name = "Add the name that ends every email.";
    setErrors(found);
    if (found.name) return focusFirstInvalid(box.current);
    if (found.ask) return void box.current?.querySelector<HTMLElement>('[role="radio"]')?.focus();
    setFail(null);
    const rest = items.filter((i) => !d.picked.includes(i));
    save.mutate(
      { case_studies: [...d.picked, ...rest], outreach_goal: askText, signature_name: d.name.trim(), signature_title: d.title.trim(), greeting: greeting as "Hi" },
      { onSuccess: () => go(4), onError: (er) => setFail(er instanceof ApiProblem ? er.message : "We could not save this just now. What you typed is still here; try again.") },
    );
  };
  const toggle = (t: string) => set({ picked: d.picked.includes(t) ? d.picked.filter((p) => p !== t) : [...d.picked, t] });

  return (
    <form ref={box} onSubmit={next} noValidate className="space-y-4">
      <StepTitle title="Proof & CTA + opt-outs">Choose what evidence to cite, what to ask for, and who to leave alone before we preview accounts.</StepTitle>
      <Facet title="Pick 1-2 proof points" aside={`${d.picked.length} of 2 picked`} hint="We weave your picked proof into the email's second sentence.">
        <ProofPicker items={items} picked={d.picked} max={2} onToggle={toggle} onAdd={(t) => set({ own: [...d.own, t], picked: d.picked.length < 2 ? [...d.picked, t] : d.picked })} />
      </Facet>
      <Facet title="What do you ask for?" hint="One clear next step at the end of the email.">
        <div role="radiogroup" aria-label="What the email asks for" className="grid gap-3 sm:grid-cols-3">
          {ASKS.map((a) => {
            const on = d.ask === a.id;
            return (
              <button key={a.id} type="button" role="radio" aria-checked={on} onClick={() => (set({ ask: a.id }), setErrors((o) => ({ ...o, ask: undefined })))} className={cx("flex min-h-24 flex-col items-start gap-2 rounded-xl border-2 p-4 text-left transition-colors duration-150", on ? "border-primary bg-surface" : "border-line bg-surface hover:bg-surface-2")}>
                <span className="flex w-full items-start justify-between">
                  <a.icon className="size-5 text-ink-2" aria-hidden />
                  <span aria-hidden className={cx("size-5 rounded-full border-2", on ? "border-primary bg-primary shadow-[inset_0_0_0_3px_var(--surface)]" : "border-line-strong")} />
                </span>
                <span className="text-body font-semibold text-ink">{a.title}</span>
              </button>
            );
          })}
        </div>
        <div className="mt-3">
          <Field label="Or in your own words" error={errors.ask}>
            {(p) => <Input {...p} value={d.other} placeholder="e.g. a short call to explore working together" onChange={(e) => (set({ other: e.target.value, ask: e.target.value.trim() ? "other" : d.ask === "other" ? "" : d.ask }), setErrors((o) => ({ ...o, ask: undefined })))} />}
          </Field>
        </div>
      </Facet>
      <Facet title="Tone" hint="Sets the greeting of every email (Hi, Hello, Dear).">
        <Segmented label="Tone" value={d.tone} onChange={(v) => set({ tone: v })} options={TONES} />
      </Facet>
      <Facet title="Who signs">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Your name" error={errors.name}>{(p) => <Input {...p} value={d.name} autoComplete="name" onChange={(e) => (set({ name: e.target.value }), setErrors((o) => ({ ...o, name: undefined })))} />}</Field>
          <Field label="Your title">{(p) => <Input {...p} value={d.title} autoComplete="organization-title" onChange={(e) => set({ title: e.target.value })} />}</Field>
        </div>
      </Facet>
      <OptOuts />
      <SaveError message={fail} />
      <StepFooter onBack={() => go(2)} note="Nothing is sent. No mailbox needed yet.">
        <Button type="submit" variant="primary" busy={save.isPending}>Show me qualified accounts <ArrowRight className="size-4" aria-hidden /></Button>
      </StepFooter>
    </form>
  );
}

/** The opt-out line every email carries, and the do-not-contact list (paste or upload; one address or domain per line). */
function OptOuts() {
  const queryClient = useQueryClient();
  const list = useQuery({ queryKey: ["suppressions"], queryFn: () => ok(client.GET("/api/settings/suppressions")) });
  const [added, setAdded] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const upload = useMutation({
    mutationFn: async (text: string) => {
      const entries = [...new Set(text.split(/[\n,;\t]+/).map((v) => v.trim().toLowerCase()).filter((v) => v && !v.startsWith("#") && v !== "email" && v !== "domain"))].slice(0, 2000);
      let done = 0;
      for (const value of entries) {
        await ok(client.POST("/api/settings/suppressions", { body: { kind: value.includes("@") ? "email" : "domain", value, reason: "manual" } }));
        done += 1;
      }
      return done;
    },
    onSuccess: (n) => {
      setAdded(`${n} added to your do-not-contact list.`);
      void queryClient.invalidateQueries({ queryKey: ["suppressions"] });
    },
  });
  const read = async (f: File | undefined) => {
    if (!f) return;
    if (f.size > 1_000_000) return setAdded("That file is over 1 MB. Split it and upload the parts.");
    upload.mutate(await f.text());
    if (file.current) file.current.value = "";
  };
  return (
    <Facet title="Opt-outs & suppression" hint="Built-in compliance and exclusions.">
      <div className="divide-y divide-line">
        <div className="flex items-start justify-between gap-4 pb-4">
          <div>
            <div className="text-body font-semibold text-ink">An opt-out line on every email</div>
            <p className="mt-1.5 inline-block rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-small text-ink-2 italic">“Not relevant? Reply ‘no’ and I won't write again.”</p>
            <p className="mt-1 inline-flex items-center gap-1 text-small text-muted"><Lock className="size-3.5" aria-hidden /> Always on: we add a plain way to say no every time.</p>
          </div>
          <Switch checked disabled onChange={() => undefined} label="Opt-out line on every email (always on)" />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 py-4">
          <div>
            <div className="text-body font-semibold text-ink">Do-not-contact list</div>
            <p className="text-small text-ink-2">
              {list.isPending ? "Reading the list…" : list.isError ? "We could not read the list." : `${list.data.length} ${list.data.length === 1 ? "entry" : "entries"} suppressed`}
              {" · "}
              <Link to="/compliance" className="font-semibold text-primary hover:underline">View list</Link>
            </p>
            {added && <p role="status" className="mt-1 text-small text-ink-2">{added}</p>}
            {upload.error && <p role="alert" className="mt-1 text-small text-error">{upload.error instanceof ApiProblem ? upload.error.message : "Some entries could not be added."}</p>}
          </div>
          <input ref={file} type="file" accept=".csv,.txt,text/csv,text/plain" className="sr-only" aria-label="Choose a do-not-contact file" onChange={(e) => void read(e.target.files?.[0])} />
          <button type="button" className={buttonClass("secondary")} disabled={upload.isPending} onClick={() => file.current?.click()}>
            <Upload className="size-4" aria-hidden /> {upload.isPending ? "Adding…" : "Upload CSV"}
          </button>
        </div>
        <div className="flex items-start justify-between gap-4 pt-4">
          <div>
            <div className="text-body font-semibold text-ink">Skip anyone who opted out from any of your mailboxes</div>
            <p className="text-small text-muted">Always on: opt-out replies in a connected inbox are read and the sender is suppressed.</p>
          </div>
          <Switch checked disabled onChange={() => undefined} label="Skip anyone who opted out (always on)" />
        </div>
      </div>
    </Facet>
  );
}
