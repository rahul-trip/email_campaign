import type { Schemas } from "../api/client";

/** What came of a company, as a job seeker records it. The engine does not read it. */
export type Outcome = Schemas["OutcomeOut"];
export type OutcomeValue = Outcome["outcome"];

export const OUTCOME_LABELS: Record<OutcomeValue, string> = {
  replied: "Replied",
  interview: "Interview",
  not_here: "Not hiring in my country",
  no: "No",
  meeting: "Meeting booked",
  not_now: "Not now",
};

/** The job seeker's four; the seller's (meeting, not now) get their screens later. */
export const OUTCOMES: OutcomeValue[] = ["replied", "interview", "not_here", "no"];

/** The same on a small chip, where no question stands beside it. */
export const OUTCOME_CHIP: Record<OutcomeValue, string> = { ...OUTCOME_LABELS, not_here: "Not in my country", no: "Said no" };
