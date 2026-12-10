/** Customer Search setup: five steps, from the company's website to a connected mailbox. */
import { useCallback, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import { useCurrent } from "../../../app/session";
import { itemsOf, isDone } from "../api";
import { Again, AllSet, Welcome } from "../Bookends";
import { OnboardingFrame, type StepDef } from "../Frame";
import { PreviewStep } from "../Preview";
import { DONE, hasLocalDraft, useChooseMode, useFinish, useRawStep, useReach, useSkip, useStepParam } from "../store";
import { useSetup } from "../../../lib/setup";
import { Block } from "../../../ui/core";
import { BriefStep } from "./Brief";
import { Company } from "./Company";
import { Proof } from "./Proof";
import { Safety } from "./Safety";

const STEPS: StepDef[] = [
  { id: 1, name: "Your company", about: "We read your website and draft what you sell." },
  { id: 2, name: "Ideal Customer Profile", about: "The kind of account and the people you want to reach." },
  { id: 3, name: "Proof and call to action", about: "Your proof points, your ask, and who to leave alone." },
  { id: 4, name: "Preview accounts", about: "See a few matching accounts and a sample email." },
  { id: 5, name: "Mailbox & safety", about: "Connect your mailbox; approved drafts are saved there." },
];

/**
 * The first step the server's setup list says is not done, in the design's order. The list holds the
 * backend's own requirements: profile (1), campaign (2), who signs (3), first leads (4), mailbox (5).
 */
export function resumeStep(list: Parameters<typeof itemsOf>[0]): number {
  const items = itemsOf(list);
  if (!isDone(items, "profile")) return 1;
  if (!isDone(items, "campaign")) return 2;
  if (!isDone(items, "signature", "legal")) return 3;
  if (!isDone(items, "leads")) return 4;
  return 5;
}

export function CustomerFlow() {
  const setup = useSetup();
  const { workspace } = useCurrent();
  const navigate = useNavigate();
  const raw = useRawStep();
  const { choose, busy } = useChooseMode(workspace.id);
  const { skip, busy: skipping } = useSkip();
  if (raw === DONE) return <AllSet />;
  if (!setup.data)
    return (
      <div className="mx-auto max-w-3xl p-6" aria-busy="true">
        <Block className="h-72" />
      </div>
    );
  // Set up again: start at step 1 with every step open, each filled from what is saved.
  const again = setup.data.reopened === true;
  // Set up again, arriving without a step: keep what is saved, start fresh, or skip.
  if (again && raw === undefined) return <Again busy={busy} onChoose={choose} onSkip={skip} skipping={skipping} />;
  const resume = again ? 5 : resumeStep(setup.data.items);
  // Welcome only for a fresh start: no step in the address, nothing done on the server, nothing typed here.
  if (raw === undefined && !again && resume === 1 && !hasLocalDraft(workspace.id))
    return <Welcome steps={STEPS} onStart={() => void navigate({ to: "/onboarding", search: { step: 1 } as never })} />;
  return <Steps resume={resume} start={again ? 1 : undefined} />;
}

function Steps({ resume, start }: { resume: number; start?: number }) {
  const { workspace } = useCurrent();
  const [first] = useState(start ?? resume);
  const [step, go] = useStepParam(STEPS.length, first);
  const [rails, setRails] = useState<Record<number, React.ReactNode>>({});
  const rail = useCallback((node: React.ReactNode) => setRails((o) => ({ ...o, [step]: node })), [step]);
  const finish = useFinish();
  // A step that is done opens freely; the next one is the furthest a person may jump to.
  const reach = useReach(`ob.reach.customer.${workspace.id}`, resume, step);
  return (
    <OnboardingFrame steps={STEPS} step={step} reach={reach} onGoto={go} rail={rails[step]}>
      {step === 1 && <Company go={go} />}
      {step === 2 && <BriefStep go={go} rail={rail} />}
      {step === 3 && <Proof go={go} rail={rail} />}
      {step === 4 && <PreviewStep go={go} rail={rail} finish={finish} />}
      {step === 5 && <Safety go={go} finish={finish} />}
    </OnboardingFrame>
  );
}
