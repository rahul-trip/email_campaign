/**
 * Every status the server reports, as a label and one of five families (design brief, Section 7).
 * Values come from outbound/domain/enums.py. An unknown value still renders: it gets a readable
 * label and the neutral family, so a new status on the server never breaks a screen.
 */

import type { Kind } from "./words";

export type Family = "working" | "attention" | "good" | "stopped" | "error";

export type StatusInfo = { label: string; family: Family };

type Vocabulary = Record<string, StatusInfo>;

const s = (label: string, family: Family): StatusInfo => ({ label, family });

export const leadStatus: Vocabulary = {
  new: s("New", "working"),
  researched: s("Researched", "working"),
  qualified: s("Qualified", "working"),
  contacts_found: s("Contacts found", "working"),
  email_ready: s("Email ready", "working"),
  copy_ready: s("Ready to approve", "good"),
  held: s("Held", "attention"),
  approved: s("Approved", "good"),
  in_sequence: s("In sequence", "good"),
  replied: s("Replied", "good"),
  completed: s("Completed", "good"),
  disqualified: s("Disqualified", "stopped"),
  rejected: s("Rejected", "stopped"),
  suppressed: s("Suppressed", "stopped"),
  failed: s("Not finished", "error"),
};

export const emailStatus: Vocabulary = {
  valid: s("Valid", "good"),
  catch_all_resolved: s("Catch-all resolved", "good"),
  unverified: s("Unverified", "stopped"),
  catch_all_pending: s("Catch-all pending", "working"),
  catch_all_unverified: s("Catch-all unverified", "attention"),
  unknown: s("Unknown", "stopped"),
  invalid: s("Invalid", "error"),
};

/** Proven safe (PLAN.md §7), or the operator chose to skip the check for this address. */
export const isSafeToSend = (status: string, verificationSkipped = false): boolean =>
  verificationSkipped || status === "valid" || status === "catch_all_resolved";

export const messageState: Vocabulary = {
  generated: s("Waiting for review", "attention"),
  approved: s("Approved", "good"),
  rejected: s("Rejected", "stopped"),
  drafted: s("Drafted", "good"),
  sent: s("Sent", "good"),
  bounced: s("Bounced", "error"),
  cancelled: s("Cancelled", "stopped"),
};

export const runStatus: Vocabulary = {
  queued: s("Queued", "working"),
  running: s("Running", "working"),
  succeeded: s("Succeeded", "good"),
  failed: s("Failed", "error"),
  cancelled: s("Cancelled", "stopped"),
};

export const importRowStatus: Vocabulary = {
  pending: s("Pending", "working"),
  needs_confirmation: s("Needs confirmation", "attention"),
  accepted: s("Accepted", "good"),
  merged: s("Merged", "good"),
  rejected: s("Rejected", "stopped"),
};

/** What discovery decided about a company it found (``CandidateVerdict``). */
export const candidateVerdict: Vocabulary = {
  accepted: s("Added", "good"),
  over_limit: s("Fits, waits for next run", "working"),
  unresolved: s("Fits, no website yet", "attention"),
  already_lead: s("Already added", "stopped"),
  rejected: s("Does not fit", "stopped"),
  unscreened: s("Not judged yet", "working"),
};

/** Where discovery looked, as the run page names it. Staff only: the server sends a customer no source (ADR 0057). */
export const discoverySource: Record<string, string> = {
  yc_directory: "Y Combinator directory",
  techeu: "Tech.eu Funding Explorer",
  role_search: "Open roles found by web search",
  hn_hiring: "HN Who is hiring",
  hiring_boards: "Company job boards",
  companies_house: "Companies House",
  exa: "Company search",
  articles: "Lists and articles",
};

const jobs = (name: string, ...codes: string[]) => Object.fromEntries(codes.map((c) => [c, name]));

/** What each service does for the workspace (as outbound/api/mcp/present.py PROVIDERS): customers see the job, never the vendor. */
const SERVICE_JOB: Record<string, string> = {
  tavily: "Web search and page reading",
  mojeek: "Web search",
  gleif: "Company register",
  directory: "Email finder",
  reply: "Their reply",
  zerobounce: "Email finder and checker",
  ...jobs("AI research and writing", "llm", "openai_compatible", "anthropic", "openai"),
  ...jobs("Email finder", "hunter", "icypeas", "anymailfinder", "enrichley", "generect", "prospeo"),
  ...jobs("Email checker", "myemailverifier", "orbisearch", "millionverifier", "bounceban", "scrubby"),
};

/** A service's code in a customer's words: a public source by its name, a vendor by its job. */
export const serviceName = (code: string): string => discoverySource[code] ?? SERVICE_JOB[code] ?? "Other service";

export const callOutcome: Vocabulary = {
  hit: s("Hit", "good"),
  miss: s("Miss", "stopped"),
  error: s("Error", "error"),
  cache_hit: s("Cache hit, free", "good"),
  blocked_by_cap: s("Blocked by cap", "attention"),
};

/**
 * A hold, in plain words: what it means and what fixes it (USER_MANUAL.md §7.1). ``action`` says
 * which control resolves it: set the country, add a person with consent, wait for the resolver,
 * or open the lead and decide.
 */
export type HoldAction = "country" | "person" | "wait" | "decide";
export type HoldInfo = { label: string; why: string; fix: string; action: HoldAction };

export const holdReason: Record<string, HoldInfo> = {
  country_unknown: {
    label: "Country unknown",
    why: "The country could not be worked out, and the rules depend on it.",
    fix: "Set the country, then release the hold.",
    action: "country",
  },
  entity_unknown: {
    label: "Company type unknown",
    why: "UK rules allow cold email only to incorporated companies, and nothing proved this one is.",
    fix: "Add a Companies House key so it can be checked, or add a person who has consented.",
    action: "person",
  },
  consent_required: {
    label: "Consent required",
    why: "The country or company type needs the person's consent before any email.",
    fix: "Add the person who agreed to be contacted, with where their consent came from.",
    action: "person",
  },
  catch_all_resolving: {
    label: "Catch-all resolving",
    why: "The address is on a server that accepts anything; a resolver is checking it (1–3 days).",
    fix: "Nothing to do. The lead is released when the resolver answers.",
    action: "wait",
  },
  catch_all_unverified: {
    label: "Catch-all unverified",
    why: "The resolver could not prove the address, and an unproven address risks a bounce.",
    fix: "Find email again checks it once more with fresh answers; otherwise leave it held.",
    action: "decide",
  },
  linkedin_contacted: {
    label: "Messaged on LinkedIn",
    why: "You messaged this person on LinkedIn, so the email waits instead of reaching them at the same time.",
    fix: "Release the hold when you want the email written and sent as well; otherwise leave it.",
    action: "decide",
  },
  needs_operator: {
    label: "Needs you",
    why: "The rules for this country are missing or incomplete.",
    fix: "Add or review the country's policy in Settings, then choose where to resume.",
    action: "decide",
  },
};

/** The labels that say it differently to a job seeker. Anything not here is the same for both kinds. */
const SEEKER_LABEL = new Map<Vocabulary, Record<string, string>>([
  [leadStatus, { qualified: "Fits", contacts_found: "People found", email_ready: "Address found", copy_ready: "Note ready", in_sequence: "Draft in your mailbox", disqualified: "Does not fit", suppressed: "Do not contact" }],
  [messageState, { generated: "Waiting for you" }],
  [emailStatus, { catch_all_resolved: "Proven", catch_all_pending: "Being checked", catch_all_unverified: "Not proven" }],
  [candidateVerdict, { accepted: "Added", over_limit: "Fits, kept for the next search", already_lead: "You have it already", unscreened: "Not judged yet, checked again in the next search" }],
]);

const SEEKER_HOLD: Record<string, Partial<HoldInfo>> = {
  entity_unknown: { why: "UK rules allow a first note only to incorporated companies, and nothing proved this one is." },
  consent_required: { why: "The country or company type needs the person's consent before any note." },
  catch_all_resolving: { label: "Address being checked", why: "Their mail server accepts every address, so this one is checked another way (1 to 3 days).", fix: "Nothing to do. The company goes on when the answer arrives." },
  catch_all_unverified: { label: "Address not proven", why: "Their mail server accepts every address, and this one could not be proven. A note to it may come back.", fix: "Find address again checks it once more; otherwise leave it held." },
  linkedin_contacted: { why: "You messaged this person on LinkedIn, so the note waits instead of reaching them at the same time.", fix: "Release the hold when you want the note written as well; otherwise leave it." },
  needs_operator: { fix: "Add or review the country's rule under Policies & privacy, then choose where to resume." },
};

const humanize = (value: string): string => {
  const words = value.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};

/** Look a value up in a vocabulary, falling back to a readable, neutral badge. */
export function describe(vocabulary: Vocabulary, value: string, kind?: Kind): StatusInfo {
  const info = vocabulary[value] ?? { label: humanize(value), family: "stopped" };
  const label = kind === "job_seeker" ? SEEKER_LABEL.get(vocabulary)?.[value] : undefined;
  return label ? { ...info, label } : info;
}

export function describeHold(reason: string, kind?: Kind): HoldInfo {
  const info = holdReason[reason] ?? { label: humanize(reason), why: "", fix: "", action: "decide" };
  return kind === "job_seeker" ? { ...info, ...SEEKER_HOLD[reason] } : info;
}

/** Where a lead is, from the funnel report's key (``waiting``, ``failed:<stage>``, ``held:<reason>``, a status). */
export function leadOutcome(key: string, kind?: Kind): string {
  if (key === "waiting") return "Waiting to start";
  if (key === "screened:no_person") return kind === "job_seeker" ? "Screened out: nobody right to write to" : "Screened out: no decision-maker found";
  if (key === "screened:no_email") return kind === "job_seeker" ? "Screened out: no address we could prove" : "Screened out: no email we could prove";
  if (key.startsWith("failed:")) return `Stopped at ${humanize(key.slice(7)).toLowerCase()}`;
  if (key.startsWith("held:")) return `Held: ${describeHold(key.slice(5), kind).label.toLowerCase()}`;
  return kind === "job_seeker" ? describe(leadStatus, key, kind).label : humanize(key);
}

/** The eight stages a lead passes through, as the journey page names them. */
export const STAGES = ["Intake", "Research", "Fit check", "People", "Email address", "Email", "Review", "Draft and outreach"] as const;
/** The same eight in a job seeker's words. */
const SEEKER_STAGE: Record<string, string> = { intake: "Added", research: "Research", qualification: "Fit check", people: "People", email: "Work address", copy: "Note", review: "Your check", outreach: "Draft in your mailbox" };
const SEEKER_STAGES: readonly string[] = Object.values(SEEKER_STAGE);
/** A seller's two stage names that differ from the server's labels. */
const SELLER_STAGE: Record<string, string> = { qualification: "Fit check", copy: "Email" };
/** A journey stage's name: the server's label for a seller, by its key for a job seeker. */
export const journeyStage = (stage: { key: string; label: string }, kind?: Kind): string => (kind === "job_seeker" ? SEEKER_STAGE[stage.key] : undefined) ?? (SELLER_STAGE[stage.key] ?? stage.label);
export const stagesFor = (kind?: Kind): readonly string[] => (kind === "job_seeker" ? SEEKER_STAGES : STAGES);

/**
 * How many stages a status has finished, for the compact stage bar in lists. Statuses that leave
 * the main path (held, failed, disqualified...) report no position: the list shows their badge,
 * and the journey page has the exact stage.
 */
const STAGES_DONE: Record<string, number> = {
  new: 1,
  researched: 2,
  qualified: 3,
  contacts_found: 4,
  email_ready: 5,
  copy_ready: 6,
  approved: 7,
  in_sequence: 8,
  replied: 8,
  completed: 8,
};

export const stagesDone = (status: string): number | null => STAGES_DONE[status] ?? null;

/** Every lead status, in pipeline order, for filters. */
export const LEAD_STATUSES = Object.keys(leadStatus);
export const HOLD_REASONS = Object.keys(holdReason);

/** The four groups a lead falls into for a person (server: `domain/outcomes.py`). */
export type Bucket = "ready" | "working" | "decision" | "screened_out" | "done";

type Lead = { status: string; bucket?: string; failure_kind?: string | null; attempts?: number; max_tries?: number; hot?: boolean };

/**
 * The status chip for a lead. A lead that "failed" because nobody could be found or proven is
 * not broken: it reads as a calm grey outcome, a retry in progress says which try it is on, and
 * only a step that broke on every try is red.
 */
export function companyStatus(c: Lead, kind?: Kind): StatusInfo {
  const seeker = kind === "job_seeker";
  if (c.status !== "failed") return describe(leadStatus, c.status, kind);
  const tries = `${Math.min(c.attempts ?? 0, c.max_tries ?? 0)} of ${c.max_tries ?? 0}`;
  const person = c.failure_kind === "no_person";
  if (c.bucket === "screened_out") return s(person ? (seeker ? "Nobody right to write to" : "No decision-maker found") : seeker ? "No address we could prove" : "No email we could prove", "stopped");
  if (c.bucket === "ready") return s(c.hot ? (seeker ? "Message on LinkedIn" : "Hot: message on LinkedIn") : "Message on LinkedIn", "good");
  if (c.bucket === "decision") return s(`Stopped after ${c.max_tries ?? ""} tries`.replace("  ", " "), "error");
  if (c.failure_kind === "no_person" || c.failure_kind === "no_email") return s(`Looking again (try ${tries})`, "working");
  return s(`Trying again (try ${tries})`, "working");
}
