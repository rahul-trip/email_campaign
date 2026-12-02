import type { Schemas } from "../api/client";

/** A person's own next step for a lead (ADR 0041): a note for them and their team. */
export type Plan = Schemas["PlanOut"];
export type PlanChoice = Plan["choice"];

export const PLAN_LABELS: Record<PlanChoice, string> = {
  approve: "Approve the email",
  linkedin: "Send the LinkedIn message",
  add_person: "Add a person",
  retry: "Retry",
  wait: "Wait",
  skip: "Skip",
};

export const PLAN_CHOICES = Object.keys(PLAN_LABELS) as PlanChoice[];

/** "1 Mar 2027", in the reader's own calendar. */
export const planDay = (iso: string): string => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

/** A plan's label with its date: "Skip until 1 Mar 2027". */
export function planLabel(plan: { choice: string; until?: string | null }): string {
  const label = PLAN_LABELS[plan.choice as PlanChoice] ?? plan.choice;
  return plan.until ? `${label} until ${planDay(plan.until)}` : label;
}

/** The whole plan on one line: "Skip until 1 Mar 2027 · call back in March". */
export const planText = (plan: Plan): string => (plan.note ? `${planLabel(plan)} · ${plan.note}` : planLabel(plan));
