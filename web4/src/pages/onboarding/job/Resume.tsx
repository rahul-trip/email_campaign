/**
 * Job step 1, Résumé: the résumé (PDF or Word) or pasted text, plus GitHub, a portfolio and LinkedIn.
 * What is read lands in "What we found" as boxes and chips a person edits in place; anything the
 * reading could not find is an amber "Needs check" row with the box to fix it.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Thinking } from "../../../ui/Thinking";
import { ArrowRight, Check, FileText, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiProblem, asUpload, client, multipart, ok, type Schemas } from "../../../api/client";
import { cx } from "../../../lib/cx";
import { StatusBadge } from "../../../ui/badges";
import { Block, Button, Card } from "../../../ui/core";
import { ChipEditor, ChipToggle, Field, Input, Segmented, Textarea } from "../../../ui/form";
import { Notice } from "../../../ui/Notice";
import { useSetup } from "../../../lib/setup";
import { isDone, itemsOf, useProfile, useSaveProfile } from "../api";
import { SaveError, StepFooter, StepTitle } from "../Frame";
import { RowList } from "../Parts";
import { MoreSources } from "../../settings/profile/Sources";
import { fillFrom, listsOf, type Seeker } from "./form";
import { DontContact, KeepPrivate } from "../../../ui/PrivacyLists";
import { useDraft } from "../store";
import { useCurrent } from "../../../app/session";
import { useTrack } from "../../../lib/track";
import { parseAnswer, promptFor, type Profile } from "../../settings/profile/changes";

type Kind = Schemas["CandidateSourceKind"];
const MAX = 5 * 1024 * 1024;
const FILES = ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const msg = (e: unknown) => (e instanceof ApiProblem ? e.message : e instanceof Error ? e.message : "That did not work. Try again.");

/** Why the draft was not made, in the person's words (never the engine's). */
class DraftFailed extends Error {
  readonly title: string;
  constructor(reason: string | null) {
    const unavailable = reason === "model_unavailable" || reason === "no_model" || reason === "daily_limit";
    super(
      reason === "daily_limit"
        ? "You have drafted as often as a day allows. Fill in the boxes yourself; nothing is lost."
        : unavailable
          ? "Drafting is unavailable right now — your sources were read. Try again in a few minutes, or fill in the boxes yourself."
          : "We could not read the sources just now. Fill in the boxes yourself; nothing is lost.",
    );
    this.title = unavailable ? "Drafting is unavailable" : "We could not read your sources";
  }
}

export function useSources() {
  return useQuery({ queryKey: ["candidate-sources"], queryFn: () => ok(client.GET("/api/candidate/sources")), staleTime: 10_000 });
}

function useChange() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["candidate-source"],
    mutationFn: (c: { kind: Kind; url: string } | { kind: Kind; file: File } | { remove: string }) => {
      if ("remove" in c) return ok(client.DELETE("/api/candidate/sources/id/{source_id}", { params: { path: { source_id: c.remove } } }));
      const path = { params: { path: { kind: c.kind } } };
      if ("url" in c) return ok(client.PUT("/api/candidate/sources/{kind}", { ...path, body: { url: c.url } }));
      if (c.file.size > MAX) throw new Error("The file is larger than 5 MB. Use a smaller file, or paste the text.");
      return ok(client.POST("/api/candidate/sources/{kind}/upload", { ...path, body: { file: asUpload(c.file) }, bodySerializer: multipart }));
    },
    onSuccess: (view) => {
      queryClient.setQueryData(["candidate-sources"], view);
      for (const k of ["candidate-sources", "setup"]) void queryClient.invalidateQueries({ queryKey: [k] });
    },
  });
}

export function Resume({ go, seeker, set }: { go: (n: number) => void; seeker: Seeker; set: (p: Partial<Seeker>) => void }) {
  const sources = useSources();
  const { words, corporate, suggested, quick } = useTrack();
  const profile = useProfile();
  const setup = useSetup();
  const change = useChange();
  const save = useSaveProfile();
  const [tab, setTab] = useState<"upload" | "paste">("upload");
  const [pastedDraft, setPastedDraft] = useDraft<{ text: string }>(`ob.pasted.${useCurrent().workspace.id}`, { text: "" });
  const pasted = pastedDraft.text;
  const setPasted = (text: string) => setPastedDraft({ text });
  const [error, setError] = useState<string | null>(null);
  const [refused, setRefused] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const resume = sources.data?.sources.find((s) => s.kind === "resume");
  const ready = sources.data?.ready ?? false;

  // The profile as saved fills what is blank, once.
  const seeded = useRef(false);
  useEffect(() => {
    if (seeded.current || !profile.data) return;
    seeded.current = true;
    set(fillFrom(seeker, profile.data as Record<string, unknown>));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile.data]);

  // The latest role and the years since the first dated job, read from the résumé by code: they fill
  // only a blank box, so what the person typed (or the draft wrote) stays.
  const guessTitle = suggested("signature_title")[0] ?? "";
  const guessYears = suggested("years")[0] ?? "";
  useEffect(() => {
    const patch: Partial<Seeker> = {};
    if (guessTitle && !seeker.title.trim()) patch.title = guessTitle;
    if (/^\d{1,2}$/.test(guessYears) && !seeker.years.trim()) patch.years = guessYears;
    if (Object.keys(patch).length) set(patch);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [guessTitle, guessYears, seeker.title, seeker.years]);

  // Once there is enough to read, ask for the draft (the server keeps one; a new one is made when none is).
  const queryClient = useQueryClient();
  const draft = useMutation({
    mutationFn: async () => {
      const kept = await ok(client.GET("/api/setup/profile-draft")).catch(() => null);
      const fields = (kept as { fields?: Record<string, unknown> } | null)?.fields;
      if (fields) return fields;
      const made = await ok(client.POST("/api/setup/profile-draft"));
      if (!made.drafted) throw new DraftFailed(made.reason ?? null);
      return made.fields as Record<string, unknown>;
    },
    onSuccess: (fields) => {
      set(fillFrom(seeker, fields));
      void queryClient.invalidateQueries({ queryKey: ["setup-suggestions"] }); // the track comes with the draft
    },
  });
  const asked = useRef(false);
  const signature = sources.data?.sources.map((s) => `${s.id}:${s.read_at}`).join();
  useEffect(() => {
    if (!ready || !profile.isSuccess) return;
    if (asked.current && draftedFor.current === signature) return;
    asked.current = true;
    draftedFor.current = signature;
    draft.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, signature, profile.isSuccess]);
  const draftedFor = useRef<string | undefined>(undefined);

  // The two private lists are saved a moment after they change (the draft's proposal or an edit), so
  // Settings shows what this step shows even if the person leaves before Continue. A refusal stays
  // quiet here; Continue says which row to fix.
  const listsKey = JSON.stringify(listsOf(seeker));
  const savedLists = useRef<string | null>(null);
  useEffect(() => {
    if (!profile.isSuccess) return;
    if (savedLists.current === null) {
      const blank = { ...seeker, avoid: [], terms: [], drafted: [] };
      savedLists.current = JSON.stringify(listsOf({ ...blank, ...fillFrom(blank, profile.data as Record<string, unknown>) }));
      return;
    }
    if (listsKey === "{}" || listsKey === savedLists.current) return;
    const timer = window.setTimeout(() => {
      savedLists.current = listsKey;
      save.mutate(JSON.parse(listsKey) as Record<string, unknown>);
    }, 800);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listsKey, profile.isSuccess]);

  const pick = (f: File | undefined) => {
    if (!f) return;
    setError(null);
    change.mutate({ kind: "resume", file: f }, { onError: (e) => setError(msg(e)) });
    if (file.current) file.current.value = "";
  };
  const addPaste = () => {
    setError(null);
    const f = new File([pasted], "pasted-profile.txt", { type: "text/plain" });
    change.mutate({ kind: "document", file: f }, { onSuccess: () => setPasted(""), onError: (e) => setError(msg(e)) });
  };
  const next = () => {
    if (!isDone(itemsOf(setup.data?.items), "sources") && !ready) {
      setError("Add your résumé to go on. No résumé? Two of GitHub, a website and LinkedIn work too.");
      file.current?.focus();
      return;
    }
    // What was typed here is saved now, not only at step 3, so it sticks when the person leaves
    // (a failed draft leaves the boxes to them). Blank boxes are not sent, so nothing is wiped.
    const n = Number(seeker.years);
    const typed = {
      ...(seeker.name.trim() && { signature_name: seeker.name.trim() }),
      ...(seeker.title.trim() && { signature_title: seeker.title.trim() }),
      ...(seeker.years.trim() && Number.isFinite(n) && { years: n }),
      ...(seeker.skills.length && { technologies: seeker.skills }),
      ...listsOf(seeker),
    };
    // The two private lists can be refused (a ticked company with no website), so the step waits
    // for them and says so here; without them it goes straight on.
    if ("avoid_companies" in typed || "private_terms" in typed) {
      setRefused(null);
      return save.mutate(typed, { onSuccess: () => go(2), onError: (e) => setRefused(msg(e)) });
    }
    if (Object.keys(typed).length) save.mutate(typed);
    go(2);
  };
  const need = (k: keyof Seeker) => !String(seeker[k]).trim();
  const label = "mb-1 block text-small font-semibold text-ink-2";

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <div className="space-y-4">
        <StepTitle title="Start with what you've already written">Upload your résumé or paste your LinkedIn or portfolio text. We fill in the rest; you correct anything we got wrong.</StepTitle>
        <Card className="space-y-4 p-5">
          <Segmented label="How to add it" value={tab} onChange={setTab} options={[{ value: "upload", label: "Upload PDF" }, { value: "paste", label: "Paste text" }]} />
          {resume && (
            <div className="flex items-center gap-3 rounded-xl border border-good-dot/40 bg-good-soft px-4 py-3">
              <FileText className="size-5 shrink-0 text-good" aria-hidden />
              <span className="min-w-0 flex-1 truncate text-body font-semibold text-ink">{resume.filename ?? "Your résumé"}</span>
              <StatusBadge kind="pass" label={resume.error ? "Could not read" : "Read"} />
            </div>
          )}
          {resume?.error && <SaveError message={resume.error} />}
          {tab === "upload" ? (
            <>
              <input ref={file} type="file" accept={FILES} className="sr-only" id="ob-resume" aria-label="Choose your résumé" onChange={(e) => pick(e.target.files?.[0])} />
              <label htmlFor="ob-resume" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files[0]); }} className={cx("flex min-h-36 cursor-pointer flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-line-strong bg-surface-2 p-4 text-center transition-colors duration-150 hover:bg-surface-3 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary", change.isPending && "opacity-60")}>
                <Upload className="size-6 text-ink-2" aria-hidden />
                <span className="text-body font-semibold text-ink">{change.isPending ? "Reading…" : resume ? "Replace your résumé" : "Drop a PDF résumé or click to choose"}</span>
                <span className="text-small text-muted">PDF or Word (.docx), up to 5 MB</span>
              </label>
            </>
          ) : (
            <div className="space-y-2">
              <Field label="Paste your LinkedIn or portfolio text">{(p) => <Textarea {...p} rows={6} value={pasted} onChange={(e) => setPasted(e.target.value)} />}</Field>
              <p className="text-small text-muted">Pasted text helps the draft, but it does not count as one of the four sources (résumé, GitHub, website, LinkedIn).</p>
              <Button busy={change.isPending} disabled={pasted.trim().length < 40} onClick={addPaste}>Add this text</Button>
            </div>
          )}
          <SaveError message={error} />
        </Card>
        <Card className="p-5" as="section" aria-label="More sources">
          <h2 className="text-heading font-semibold text-ink">More sources <span className="font-normal text-muted">(optional)</span></h2>
          <p className="text-small text-muted">No résumé? Two of LinkedIn, GitHub and a website work too. Documents add detail.</p>
          <MoreSources />
        </Card>
        <OwnAssistant seeker={seeker} set={set} />
      </div>

      <Card className="p-5" as="section" aria-label="What we found">
        <div className="mb-4 flex items-baseline justify-between gap-3 border-b border-line pb-3">
          <h2 className="text-heading font-semibold text-ink">What we found</h2>
          <span className="text-small text-muted">Click any field to edit</span>
        </div>
        {!ready ? (
          <Notice title="Nothing read yet">{sources.isPending ? "Looking at your sources…" : "Add your résumé on the left and what we find appears here."}</Notice>
        ) : draft.isPending ? (
          <div className="space-y-3" aria-busy="true" role="status"><p className="text-small text-muted">Reading your sources. This takes up to a few minutes.</p><Thinking steps={["Reading your résumé","Checking facts against it","Drafting your profile"]} every={20000} delayMs={0} showElapsed /><Block className="h-10" /><Block className="h-10" /><Block className="h-28" /></div>
        ) : (
          <div className="space-y-5">
            {draft.error && <Notice tone="warn" title={draft.error instanceof DraftFailed ? draft.error.title : "We could not read your sources"}>{msg(draft.error)}</Notice>}
            <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_7rem]">
              <Field label="Current title">{(p) => <Input {...p} value={seeker.title} onChange={(e) => set({ title: e.target.value })} />}</Field>
              <Field label="Years">{(p) => <Input {...p} inputMode="numeric" value={seeker.years} onChange={(e) => set({ years: e.target.value.replace(/\D/g, "").slice(0, 2) })} />}</Field>
            </div>
            {!seeker.years.trim() && quick("years").length > 0 && (
              <div className="flex flex-wrap gap-2" role="group" aria-label="Years: quick answers">
                {quick("years").slice(0, 8).map((a) => <ChipToggle key={a.value} picked={false} onToggle={() => set({ years: a.value })}>{a.label}</ChipToggle>)}
              </div>
            )}
            <div>
              <div className={label}>{words.skills}</div>
              <ChipEditor label={words.skills} values={seeker.skills} onChange={(v) => set({ skills: v })} placeholder="Add a skill" />
            </div>
            <div>
              <div className={label}>Achievements</div>
              <RowList label="Achievements" icon={Check} values={seeker.proof} onChange={(v) => set({ proof: v })} placeholder="Something you did, with a number if you can" empty="None found. Add one or two you are proud of." />
            </div>
            {(need("name") || need("location") || need("overlap") || need("title") || need("years")) && (
              <div className="space-y-2" role="group" aria-label="Needs check">
                {need("name") && <Row label="Your name" why="Not found. It ends every note.">{(p) => <Input {...p} value={seeker.name} autoComplete="name" onChange={(e) => set({ name: e.target.value })} />}</Row>}
                {need("location") && <Row label="Location" why="Not found. Where do you live?">{(p) => <Input {...p} value={seeker.location} placeholder="e.g. Lisbon, Portugal" onChange={(e) => set({ location: e.target.value })} />}</Row>}
                {need("overlap") && <Row label={words.overlapRow} why="Not found.">{(p) => <Input {...p} value={seeker.overlap} placeholder={words.overlapExample} onChange={(e) => set({ overlap: e.target.value })} />}</Row>}
              </div>
            )}
            {!need("name") && (
              <Field label="Your name">{(p) => <Input {...p} value={seeker.name} autoComplete="name" onChange={(e) => set({ name: e.target.value })} />}</Field>
            )}
            {(corporate || !!seeker.avoid?.length) && <DontContact values={seeker.avoid ?? []} onChange={(avoid) => set({ avoid })} />}
            {(corporate || !!seeker.terms?.length) && <KeepPrivate values={seeker.terms ?? []} onChange={(terms) => set({ terms })} />}
            {/* The button sits in a fixed footer: bring the reason into view. */}
            {refused && (
              <div ref={(el) => el?.scrollIntoView({ block: "center" })}>
                <SaveError message={refused} />
              </div>
            )}
            <p className="text-small text-muted">
              Source: {sources.data?.sources.filter((s) => s.counted).length ?? 0} source(s) read
              {sources.data?.sources.some((s) => s.kind === "resume") ? " including your résumé" : ""}.
            </p>
          </div>
        )}
      </Card>
      <StepFooter note="Nothing is sent. No mailbox needed yet.">
        <Button variant="primary" onClick={next} busy={change.isPending || save.isPending}>Continue to target roles <ArrowRight className="size-4" aria-hidden /></Button>
      </StepFooter>
    </div>
  );
}

/** An amber row: what is missing, and the box to fix it right there. */
function Row({ label, why, children }: { label: string; why: string; children: Parameters<typeof Field>[0]["children"] }) {
  return (
    <div className="rounded-xl border border-attention-dot/50 bg-attention-soft p-3">
      <div className="mb-1.5 flex flex-wrap items-center gap-2"><StatusBadge kind="check" /> <span className="text-body text-ink">{why}</span></div>
      <Field label={label}>{children}</Field>
    </div>
  );
}

/** "Use your own chat assistant": copy a prompt, paste its JSON answer, and it fills the blank boxes below. Nothing is saved here. */
function OwnAssistant({ seeker, set }: { seeker: Seeker; set: (p: Partial<Seeker>) => void }) {
  const template = useQuery({ queryKey: ["sender-template", "current"], queryFn: () => ok(client.GET("/api/settings/sender-profile/template", { params: { query: { current: true } } })) as Promise<Profile> });
  const [answer, setAnswer] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const prompt = template.data ? promptFor(template.data, []) : "";
  const fill = () => {
    if (!template.data) return;
    try {
      set(fillFrom(seeker, parseAnswer(answer, template.data) as Record<string, unknown>));
      setNote({ ok: true, text: "Filled what was blank. Check every box below." });
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : "That answer could not be read." });
    }
  };
  return (
    <Card className="p-5 max-sm:hidden" as="section" aria-label="Use your own chat assistant">
      <details>
        <summary className="cursor-pointer text-heading font-semibold text-ink">Use your own chat assistant <span className="font-normal text-muted">(optional)</span></summary>
        <div className="mt-3 space-y-3">
          <p className="text-small text-muted">1. Copy this prompt into ChatGPT, Claude or Gemini, with your résumé. It answers with JSON.</p>
          <Button size="sm" variant="secondary" disabled={!prompt} onClick={() => void navigator.clipboard.writeText(prompt).catch(() => undefined)}>Copy the prompt</Button>
          <Field label="2. Paste its answer">{(p) => <Textarea {...p} rows={4} className="font-mono text-small" value={answer} onChange={(e) => (setAnswer(e.target.value), setNote(null))} />}</Field>
          <Button size="sm" variant="secondary" disabled={!answer.trim() || !template.data} onClick={fill}>Fill the form</Button>
          {note && <p role="status" className={cx("text-small", note.ok ? "text-good" : "text-error")}>{note.text}</p>}
        </div>
      </details>
    </Card>
  );
}
