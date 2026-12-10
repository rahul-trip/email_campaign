/**
 * Job step 3, Proof & tone: pick the 2 to 3 things every note stands on, the tone and the length. A
 * live preview shows the shape of a note. Continue saves the profile (which confirms it) and has the
 * brief written from the search, which can take up to a minute.
 */
import { useMutation } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiProblem } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { useTrack } from "../../../lib/track";
import { Button } from "../../../ui/core";
import { Segmented } from "../../../ui/form";
import { Notice } from "../../../ui/Notice";
import { activeOf, useCampaigns, useProfile, useSaveProfile } from "../api";
import { SaveError, StepFooter, StepTitle } from "../Frame";
import { NotePreview, ProofPicker, TrueCheck } from "../Parts";
import { useDraft } from "../store";
import { emptyWant, listsOf, writeBrief, type Seeker, type Want } from "./form";

const TONES = [
  { value: "peer", label: "Peer-to-peer", greeting: "Hi", help: "" },
  { value: "warm", label: "Warm", greeting: "Hello", help: "Friendly and personal, still brief." },
  { value: "direct", label: "Direct", greeting: "Hi", help: "Gets to the point in the first line." },
] as const;
type Tone = (typeof TONES)[number]["value"];

export function Proof({ go, rail, seeker, set }: { go: (n: number) => void; rail: (node: React.ReactNode) => void; seeker: Seeker; set: (p: Partial<Seeker>) => void }) {
  const { workspace } = useCurrent();
  const [d, setD] = useDraft<{ picked: string[]; tone: Tone; length: 80 | 120 }>(`ob.jobproof.${workspace.id}`, { picked: seeker.proof.slice(0, 2), tone: "peer", length: 80 });
  const profile = useProfile();
  const campaigns = useCampaigns();
  const save = useSaveProfile();
  const brief = useMutation({ mutationFn: async () => {
    const campaign = activeOf(campaigns.data);
    const raw = window.localStorage.getItem(`ob.want.${workspace.id}`);
    const want = { ...emptyWant(seeker.roles), ...(raw ? (JSON.parse(raw) as Partial<Want>) : {}) };
    if (campaign) await writeBrief(campaign, want);
  } });
  const [errors, setErrors] = useState<{ name?: string; proof?: string }>({});
  const [fail, setFail] = useState<string | null>(null);
  // What was saved last time is remembered as a fingerprint: unchanged answers keep the brief and the tick.
  const fpKey = `ob.fp.job.${workspace.id}`;
  const stored = () => {
    try {
      return window.localStorage.getItem(fpKey);
    } catch {
      return null;
    }
  };
  const [sure, setSure] = useState(() => stored() !== null);
  const box = useRef<HTMLFormElement>(null);
  const { words } = useTrack();
  const tone = TONES.find((t) => t.value === d.tone)!;

  // The person's own casing is kept: titles carry acronyms (GenAI, SRE) that lower-casing would break.
  useEffect(() => {
    const first = seeker.name.split(" ")[0] || "your name";
    // "GenAI Architect / Associate Manager": the first title reads as one sentence.
    const title = seeker.title?.split(/\s+\/\s+/)[0]?.trim();
    rail(
      <NotePreview
        title="How a note will sound"
        subject={`${seeker.roles[0] ?? words.subjectRole} role`}
        greeting={tone.greeting}
        name="Maya"
        opener={`I'm ${title ? `${/^[aeiou]/i.test(title) ? "an" : "a"} ${title}` : words.someone}${seeker.skills.length ? ` working with ${seeker.skills.slice(0, 3).join(", ")}` : ""}, ${words.previewLike}`}
        proof={d.length === 80 ? d.picked.slice(0, 2) : d.picked}
        ask={words.previewAsk}
        signoff={`Best, ${first}`}
      />,
    );
  }, [d, seeker, tone, words, rail]);

  const next = (e: React.FormEvent) => {
    e.preventDefault();
    if (!sure) return;
    const found: typeof errors = {};
    if (!seeker.name.trim()) found.name = "Add your name: it ends every note.";
    if (!d.picked.length) found.proof = "Pick at least one thing to stand on, or add your own.";
    setErrors(found);
    if (found.proof) return;
    if (found.name) return void window.scrollTo({ top: 0 });
    setFail(null);
    const rest = seeker.proof.filter((p) => !d.picked.includes(p));
    const n = Number(seeker.years);
    const body = {
        company_name: seeker.name.trim(),
        signature_name: seeker.name.trim(),
        signature_title: seeker.title.trim(),
        years: seeker.years.trim() && Number.isFinite(n) ? n : null,
        narrative: seeker.narrative.trim(),
        case_studies: [...d.picked, ...rest],
        technologies: seeker.skills,
        roles_sought: seeker.roles.slice(0, 10),
        location: seeker.location.trim(),
        notice_period: seeker.notice.trim(),
        overlap_hours: seeker.overlap.trim(),
        timezone: seeker.timezone ?? "",
        ...listsOf(seeker),
        greeting: tone.greeting,
        outreach_goal: "a short chat about whether my background fits",
    };
    let print = "";
    try {
      print = JSON.stringify([body, window.localStorage.getItem(`ob.want.${workspace.id}`)]);
    } catch {
      /* no storage: always save */
    }
    if (print && stored() === print && activeOf(campaigns.data)) return go(4);
    save.mutate(
      body,
      {
        onSuccess: () => {
          if (print) {
            try {
              window.localStorage.setItem(fpKey, print);
            } catch {
              /* kept only for this visit */
            }
          }
          brief.mutate(undefined, { onSettled: () => go(4) });
        },
        onError: (er) => setFail(er instanceof ApiProblem ? er.message : "We could not save this just now. What you picked is still here; try again."),
      },
    );
  };
  const toggle = (t: string) => (setD({ picked: d.picked.includes(t) ? d.picked.filter((p) => p !== t) : [...d.picked, t] }), setErrors((o) => ({ ...o, proof: undefined })));
  void profile;

  return (
    <form ref={box} onSubmit={next} noValidate className="space-y-5">
      <StepTitle title="Pick the 2-3 things you want every note to stand on" />
      {!seeker.name.trim() && <Notice tone="warn" title="Your name is missing">Add it on the first step; it ends every note.</Notice>}
      <div>
        <div className="mb-2 flex items-baseline justify-between gap-3">
          <h2 className="text-heading font-semibold text-ink">Proof points from your background</h2>
          <span className="tnum whitespace-nowrap rounded-full bg-primary-soft px-2.5 text-label font-semibold text-primary-on-soft">{d.picked.length} of 3 picked</span>
        </div>
        <ProofPicker items={seeker.proof} picked={d.picked} max={3} onToggle={toggle} onAdd={(t) => { set({ proof: [...seeker.proof, t] }); if (d.picked.length < 3) setD({ picked: [...d.picked, t] }); }} />
        {errors.proof && <p role="alert" className="mt-2 text-small text-error">{errors.proof}</p>}
      </div>
      <div className="grid gap-6 sm:grid-cols-2">
        <div>
          <div className="mb-2 text-heading font-semibold text-ink">Tone</div>
          <Segmented label="Tone" value={d.tone} onChange={(v) => setD({ tone: v })} options={TONES} />
          <p className="mt-2 text-small text-muted">{tone.value === "peer" ? words.peerHelp : tone.help} It sets the greeting ({tone.greeting}).</p>
        </div>
        <div>
          <div className="mb-2 text-heading font-semibold text-ink">Length</div>
          <Segmented label="Length" value={String(d.length) as "80" | "120"} onChange={(v) => setD({ length: Number(v) as 80 | 120 })} options={[{ value: "80", label: "~80 words" }, { value: "120", label: "~120 words" }]} />
          <p className="mt-2 text-small text-muted">Shown in the preview. The writer is not given a length yet.</p>
        </div>
      </div>
      <SaveError message={fail} />
      {brief.isPending && <p role="status" className="text-small text-muted">Writing what we look for from your answers. It can take up to a minute; please stay on this page.</p>}
      <StepFooter onBack={() => go(2)} note={<TrueCheck checked={sure} onChange={setSure} about="Confirms your whole profile: steps 1 to 3." />}>
        <Button type="submit" variant="primary" busy={save.isPending || brief.isPending} disabled={!sure} disabledReason="Tick the box that confirms it first.">Show me matching companies <ArrowRight className="size-4" aria-hidden /></Button>
      </StepFooter>
    </form>
  );
}
