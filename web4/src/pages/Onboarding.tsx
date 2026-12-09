import { Link } from "@tanstack/react-router";
import { useIsAdmin } from "../app/session";
import { useMode } from "../mode/ModeContext";
import { buttonClass } from "../ui/core";
import { Notice } from "../ui/Notice";
import { CustomerFlow } from "./onboarding/customer/Flow";
import { JobFlow } from "./onboarding/job/Flow";

/** Setup, full screen. The two modes fill the same backend setup but walk different paths. */
export function OnboardingPage() {
  const job = useMode().mode === "job";
  const admin = useIsAdmin();
  if (!admin)
    return (
      <main className="mx-auto max-w-xl space-y-4 p-6">
        <Notice tone="info" title="Setup is for admins">
          {job ? "Setting up the workspace is for its admins. Ask one of them." : "Setting up the workspace is for admins. Ask one of yours."}
        </Notice>
        <Link to="/" className={buttonClass("secondary")}>Back to {job ? "Your desk" : "Today"}</Link>
      </main>
    );
  return job ? <JobFlow /> : <CustomerFlow />;
}
