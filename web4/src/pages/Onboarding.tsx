import { useMode } from "../mode/ModeContext";
import { CustomerFlow } from "./onboarding/customer/Flow";
import { JobFlow } from "./onboarding/job/Flow";

/** Setup, full screen. The two modes fill the same backend setup but walk different paths. */
export function OnboardingPage() {
  return useMode().mode === "job" ? <JobFlow /> : <CustomerFlow />;
}
