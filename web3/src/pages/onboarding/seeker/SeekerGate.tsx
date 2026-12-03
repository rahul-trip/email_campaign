/** What a job seeker sees in place of the app until they have said what they want. The form is setup step 4's. */
import { Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import { useIsAdmin } from "../../../app/session";
import { SEEKER_NEXT, SEEKER_STEPS, seekerProgress } from "../../../lib/seeker";
import { useSetup } from "../../../lib/setup";
import { buttonClass, Callout } from "../../../ui/core";
import { Guide } from "../../../ui/Guide";
import { useJobSearch, WantForm } from "./JobSearch";

export function SeekerGate() {
  const admin = useIsAdmin();
  const setup = useSetup();
  const s = useJobSearch();
  if (!setup.data) return null;
  const { next: step, done } = seekerProgress(setup.data.items);
  const next = SEEKER_NEXT[step];
  const before = step < 4;
  return (
    <div data-tour="campaign-gate" className="animate-rise space-y-6">
      <header>
        <h1 className="text-[1.75rem] leading-9 font-semibold tracking-tight text-ink">Tell Outbound what you are looking for</h1>
        <p className="mt-1.5 max-w-[65ch] text-body text-muted">The rest of the app opens once your job search is saved.</p>
      </header>
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 xl:sticky xl:top-22 xl:order-2">
          <Guide
            value={["Companies that fit you, and the work address of the right person there.", "A short note to that person for you to check. You send it yourself."]}
            steps={SEEKER_STEPS}
            step={step}
            done={done}
            state={s.saving ? "waiting" : s.save.error ? "failed" : undefined}
            now={!admin ? "Ask an admin of this workspace to finish the setup." : s.saving ? "Wait while your job search is saved and written up." : s.save.error ? "Your job search was not saved. Correct what the message says and save again." : before ? next?.now : "Pick a starting point or fill in the form, then save it."}
            then={!admin ? "Everything opens as soon as they have." : before ? `${next?.then} You can also save your job search here now.` : "After that comes step 5, First companies."}
            action={
              admin &&
              before && (
                <Link to="/onboarding" className={buttonClass("primary")}>
                  Continue setup <ArrowRight className="size-4" aria-hidden />
                </Link>
              )
            }
          />
        </div>
        <div className="min-w-0">
          {admin ? <WantForm s={s} saveLabel="Save my job search" /> : <Callout title="An admin has to set this up">This workspace has no job search yet.</Callout>}
        </div>
      </div>
    </div>
  );
}
