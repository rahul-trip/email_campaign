/**
 * What a job seeker sees in place of the app until their job search is saved. Setup saves it with
 * the profile (Check and confirm); the form here is for a profile confirmed without one. Before
 * that the one thing to do is the step that is open, so the gate names it and links to it.
 */
import { Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import { useIsAdmin } from "../../../app/session";
import { SEEKER_STEPS, seekerProgress } from "../../../lib/seeker";
import { useSetup } from "../../../lib/setup";
import { buttonClass, Callout } from "../../../ui/core";
import { Steps } from "../../../ui/Guide";
import { useJobSearch, WantForm } from "./JobSearch";

/** Why the open step comes first, in one line. */
const FIRST: Record<number, string> = {
  2: "Everything is suggested from your résumé. Nothing else can start before it.",
  3: "What we read in your résumé is waiting: add what is right, then confirm it once.",
};

export function SeekerGate() {
  const admin = useIsAdmin();
  const setup = useSetup();
  const s = useJobSearch();
  if (!setup.data) return null;
  const progress = seekerProgress(setup.data.items);
  const { next: step, done } = progress;
  const earlier = step < 4;
  const name = SEEKER_STEPS[step - 1];
  const missing = progress.missing(step);
  return (
    <div data-tour="campaign-gate" className="animate-rise">
      <h1 className="text-title font-semibold text-ink">{earlier ? "Finish setting up" : "What are you looking for?"}</h1>
      <p className="mb-4 text-small text-muted">{earlier ? `Step ${step} of ${SEEKER_STEPS.length} is next. The rest opens once setup is through Check and confirm.` : "The rest opens once this is saved."}</p>
      <Steps steps={SEEKER_STEPS} step={step} done={done} />
      {!admin ? (
        <Callout title="An admin has to set this up">This workspace has no job search yet.</Callout>
      ) : earlier ? (
        <section data-testid="continue-setup" aria-label="Continue setup" className="card flex flex-wrap items-center gap-x-4 gap-y-3 p-4">
          <div className="min-w-0 flex-1 basis-64">
            <h2 className="text-heading font-semibold text-ink">
              Next: {name}
              {missing && <span className="font-normal text-muted"> ({missing})</span>}
            </h2>
            <p className="text-body text-ink-2">{FIRST[step]}</p>
          </div>
          <Link to="/onboarding" search={{ step } as never} className={buttonClass("primary", "md", "max-sm:w-full pointer-coarse:h-11")}>
            Continue setup: {name} <ArrowRight className="size-4" aria-hidden />
          </Link>
        </section>
      ) : (
        <WantForm s={s} saveLabel="Save my job search" />
      )}
    </div>
  );
}
