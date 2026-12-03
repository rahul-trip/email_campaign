/** What a job seeker sees in place of the app until they have said what they want. The form is setup step 4's. */
import { Link } from "@tanstack/react-router";
import { useIsAdmin } from "../../../app/session";
import { SEEKER_STEPS, seekerProgress } from "../../../lib/seeker";
import { useSetup } from "../../../lib/setup";
import { buttonClass, Callout } from "../../../ui/core";
import { Steps } from "../../../ui/Guide";
import { useJobSearch, WantForm } from "./JobSearch";

export function SeekerGate() {
  const admin = useIsAdmin();
  const setup = useSetup();
  const s = useJobSearch();
  if (!setup.data) return null;
  const { next: step, done } = seekerProgress(setup.data.items);
  return (
    <div data-tour="campaign-gate" className="animate-rise">
      <h1 className="text-title font-semibold text-ink">What are you looking for?</h1>
      <p className="mb-4 text-small text-muted">The rest opens once this is saved.</p>
      <Steps
        steps={SEEKER_STEPS}
        step={step}
        done={done}
        action={
          admin && step < 4 ? (
            <Link to="/onboarding" className={buttonClass("secondary", "sm")}>
              Continue setup
            </Link>
          ) : undefined
        }
      />
      {admin ? <WantForm s={s} saveLabel="Save my job search" /> : <Callout title="An admin has to set this up">This workspace has no job search yet.</Callout>}
    </div>
  );
}
