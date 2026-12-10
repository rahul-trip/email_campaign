import type { Schemas } from "../api/client";
import type { Mode } from "../mode/dictionary";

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

/** The job seeker's four. */
export const OUTCOMES: OutcomeValue[] = ["replied", "interview", "not_here", "no"];
/** The seller's four: the same screens, their own words. */
export const SELLER_OUTCOMES: OutcomeValue[] = ["replied", "meeting", "not_now", "no"];

/** The same on a small chip, where no question stands beside it. */
export const OUTCOME_CHIP: Record<OutcomeValue, string> = { ...OUTCOME_LABELS, not_here: "Not in my country", no: "Said no" };

const SELLER_CHIPS: Partial<Record<OutcomeValue, string>> = { no: "Said no" };

/** The outcomes a workspace of this kind may record, in the order they are shown. */
export const outcomesFor = (mode: Mode): OutcomeValue[] => (mode === "job" ? OUTCOMES : SELLER_OUTCOMES);
/** An outcome in the words of the workspace's kind (the seller's labels are the shared ones). */
export const outcomeLabel = (_mode: Mode, v: OutcomeValue): string => OUTCOME_LABELS[v];
export const outcomeChip = (mode: Mode, v: OutcomeValue): string => (mode === "job" ? OUTCOME_CHIP[v] : (SELLER_CHIPS[v] ?? OUTCOME_LABELS[v]));
