/** What a run's stored counts mean, in one place for the list and the detail page. */
import type { Kind } from "../../lib/words";

export type Counts = Record<string, Record<string, number>>;

/** The steps a run goes through, in order (a run that is still going has finished only the first few). */
export const STAGES = ["research", "gate", "contacts", "email", "copy", "deliver"] as const;

export const STAGE_LABEL: Record<string, string> = {
  research: "Research",
  gate: "Fit check",
  contacts: "Find people",
  email: "Find emails",
  copy: "Write emails",
  deliver: "Save drafts",
  discovery: "Discovery",
};

const SEEKER_STAGE_LABEL: Record<string, string> = { email: "Find work addresses", copy: "Write notes" };
export const stageLabel = (stage: string, kind?: Kind): string | undefined => (kind === "job_seeker" ? SEEKER_STAGE_LABEL[stage] : undefined) ?? STAGE_LABEL[stage];

/** Where a company stopped, as a job seeker reads it: "Stopped while finding a work address". */
const SEEKER_STOPPED: Record<string, string> = { research: "doing the research", gate: "checking the fit", contacts: "finding people", email: "finding a work address", copy: "writing the note", deliver: "saving the draft" };
export const stoppedWhile = (stage: string | null | undefined) => `Stopped while ${SEEKER_STOPPED[stage ?? ""] ?? "working on it"}`;

export const OUTCOME_LABEL: Record<string, string> = {
  advanced: "moved on",
  held: "held",
  failed: "could not continue",
  suppressed: "suppressed",
  deferred: "will retry",
  waiting: "waiting for credits",
  skipped: "skipped",
};

/** What a running discovery run is doing now (the API's `phase`, set only while it runs). */
export const PHASE_LABEL: Record<string, string> = {
  looking: "Looking for companies",
  screening: "Checking fit",
  researching: "Researching the leads",
};

export const phaseLabel = (phase: string, kind?: Kind): string | undefined => (kind === "job_seeker" && phase === "researching" ? "Researching the companies" : PHASE_LABEL[phase]);

/** True while discovery itself is still at work (before the leads are researched). */
export function discovering(phase: string | null | undefined): boolean {
  return phase === "looking" || phase === "screening";
}

/** The stored counts by step; other keys (a running run's `phase`, a failed run's `error`) are not steps and are left out. */
export function countsOf(raw: unknown): Counts {
  const out: Counts = {};
  for (const [stage, value] of Object.entries((raw ?? {}) as Record<string, unknown>)) {
    if (value && typeof value === "object") out[stage] = value as Record<string, number>;
  }
  return out;
}

export interface Totals {
  moved: number;
  held: number;
  failed: number;
  retry: number;
  waiting: number;
  newLeads: number;
  alreadyLeads: number;
  searches: number;
  hasDiscovery: boolean;
}

/** Leads are counted once per step they went through, so "moved" is steps completed, not distinct leads. */
export function totalsOf(raw: unknown): Totals {
  const counts = countsOf(raw);
  const t: Totals = { moved: 0, held: 0, failed: 0, retry: 0, waiting: 0, newLeads: 0, alreadyLeads: 0, searches: 0, hasDiscovery: false };
  for (const [stage, outcomes] of Object.entries(counts)) {
    if (stage === "discovery") {
      t.hasDiscovery = true;
      t.newLeads = outcomes["new leads"] ?? 0;
      t.alreadyLeads = outcomes["already leads"] ?? 0;
      t.searches = outcomes.searches ?? 0;
      continue;
    }
    t.moved += outcomes.advanced ?? 0;
    t.held += outcomes.held ?? 0;
    t.failed += outcomes.failed ?? 0;
    t.retry += outcomes.deferred ?? 0;
    t.waiting += outcomes.waiting ?? 0;
  }
  return t;
}

/** How many of the steps have reported, for a run that is still going. */
export function stagesDone(raw: unknown): number {
  const counts = countsOf(raw);
  return STAGES.filter((s) => s in counts).length;
}

/** A sentence for the discovery part of a run, or null when it did no discovery. */
export function discoveryLine(t: Totals, kind?: Kind): string | null {
  if (!t.hasDiscovery) return null;
  const tried = t.searches ? ` in ${t.searches} search${t.searches === 1 ? "" : "es"}` : "";
  if (t.newLeads === 0 && t.alreadyLeads > 0) return `Discovery found only companies you already have${tried}. The next run takes new angles.`;
  if (t.newLeads === 0) return `Discovery found no new companies${tried}.`;
  if (kind === "job_seeker") return `Discovery added ${t.newLeads} ${t.newLeads === 1 ? "company" : "companies"}${tried}${t.alreadyLeads ? `, skipping ${t.alreadyLeads} you already have` : ""}.`;
  return `Discovery added ${t.newLeads} new lead${t.newLeads === 1 ? "" : "s"}${tried}${t.alreadyLeads ? `, skipping ${t.alreadyLeads} you already have` : ""}.`;
}
