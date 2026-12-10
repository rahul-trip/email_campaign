/** Job Search setup: five steps, from the résumé to the mailbox, which is asked for only on the first approve. */
import { useNavigate } from "@tanstack/react-router";
import { useCallback, useState } from "react";
import { useCurrent } from "../../../app/session";
import { useSetup } from "../../../lib/setup";
import { Block } from "../../../ui/core";
import { isDone, itemsOf, useProfile } from "../api";
import { Again, AllSet, Welcome } from "../Bookends";
import { OnboardingFrame, type StepDef } from "../Frame";
import { PreviewStep } from "../Preview";
import { DONE, hasLocalDraft, useChooseMode, useDraft, useFinish, useRawStep, useReach, useSkip, useStepParam } from "../store";
import { seekerOf, type Seeker } from "./form";
import { JobMailbox } from "./Mailbox";
import { Proof } from "./Proof";
import { Resume } from "./Resume";
import { Roles } from "./Roles";

const STEPS: StepDef[] = [
  { id: 1, name: "Résumé", about: "Add your résumé or links; we draft your profile from them." },
  { id: 2, name: "Target roles", about: "The roles and places you want, and what makes one worth it." },
  { id: 3, name: "Proof & tone", about: "What every note stands on, and how it sounds." },
  { id: 4, name: "Preview matches", about: "See a few matching companies and a sample note." },
  { id: 5, name: "Mailbox", hint: "only when you approve a note", about: "Asked for only when you approve your first note." },
];

/**
 * The first step the server's setup list says is not done, in the design's order: sources (1), the
 * profile (2, 3), the job search (4). The mailbox is never a step a person must stop at.
 */
export function resumeStep(list: Parameters<typeof itemsOf>[0]): number {
  const items = itemsOf(list);
  if (!isDone(items, "sources")) return 1;
  if (!isDone(items, "profile", "signature")) return 2;
  if (!isDone(items, "campaign")) return 3;
  return 4;
}

export function JobFlow() {
  const setup = useSetup();
  const profile = useProfile();
  const { workspace } = useCurrent();
  const navigate = useNavigate();
  const raw = useRawStep();
  const { choose, busy } = useChooseMode(workspace.id);
  const { skip, busy: skipping } = useSkip();
  if (raw === DONE) return <AllSet />;
  // Welcome only for a fresh start: no step in the address, nothing done on the server, nothing typed here.
  const again = setup.data?.reopened === true;
  // Set up again, arriving without a step: keep what is saved, start fresh, or skip.
  if (again && raw === undefined) return <Again busy={busy} onChoose={choose} onSkip={skip} skipping={skipping} />;
  if (setup.data && raw === undefined && !again && resumeStep(setup.data.items) === 1 && !hasLocalDraft(workspace.id))
    return <Welcome steps={STEPS} onStart={() => void navigate({ to: "/onboarding", search: { step: 1 } as never })} />;
  if (!setup.data || !profile.data)
    return (
      <div className="mx-auto max-w-3xl p-6" aria-busy="true">
        <Block className="h-72" />
      </div>
    );
  // Set up again: start at step 1 with every step open, each filled from what is saved.
  return <Steps resume={again ? 5 : resumeStep(setup.data.items)} start={again ? 1 : undefined} initial={seekerOf(profile.data)} />;
}

function Steps({ resume, start, initial }: { resume: number; start?: number; initial: Seeker }) {
  const { workspace } = useCurrent();
  const [first] = useState(start ?? resume);
  const [step, go] = useStepParam(STEPS.length, first);
  // One form for steps 1-3; what the person typed is kept on this device and wins over the server's copy.
  const [seeker, set] = useDraft<Seeker>(`ob.seeker.${workspace.id}`, initial);
  const [rails, setRails] = useState<Record<number, React.ReactNode>>({});
  const rail = useCallback((node: React.ReactNode) => setRails((o) => ({ ...o, [step]: node })), [step]);
  const finish = useFinish();
  const reach = useReach(`ob.reach.job.${workspace.id}`, resume, step);
  return (
    <OnboardingFrame steps={STEPS} step={step} reach={reach} onGoto={go} rail={rails[step]}>
      {step === 1 && <Resume go={go} seeker={seeker} set={set} />}
      {step === 2 && <Roles go={go} rail={rail} seeker={seeker} set={set} />}
      {step === 3 && <Proof go={go} rail={rail} seeker={seeker} set={set} />}
      {step === 4 && <PreviewStep go={go} rail={rail} finish={finish} />}
      {step === 5 && <JobMailbox go={go} finish={finish} />}
    </OnboardingFrame>
  );
}
