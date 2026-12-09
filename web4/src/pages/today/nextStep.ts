/**
 * The Today welcome's rules, with no I/O: the greeting, the profile snapshot's facts, how complete the
 * profile is, and the one next step. Kept apart from the component so each is unit-tested.
 */

export type Mode = "job" | "customer";
export type Profile = Record<string, unknown>;

/** Where a link goes. Paths are the app's own (`/onboarding`, `/review`, ...). */
export type Target = { to: string; search?: Record<string, string> };

export type Fact = { key: string; label: string; value: string; missing: boolean };

const text = (v: unknown): string => (typeof v === "string" ? v.trim() : typeof v === "number" ? String(v) : "");
const list = (v: unknown): string[] => (Array.isArray(v) ? v.map((x) => text(x)).filter(Boolean) : []);

/** Good morning until noon, afternoon until six, evening after: the browser's clock, never the server's. */
export function greeting(hour: number): string {
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

/** The first name only, from the signed-in person's name, else the profile's signature; never an email. */
export function firstName(userName: string | null | undefined, signature: unknown): string {
  for (const n of [userName, text(signature)]) {
    const first = (n ?? "").trim().split(/\s+/)[0] ?? "";
    if (first && !first.includes("@")) return first;
  }
  return "";
}

/** The sources a job seeker's profile is drafted from, in the order a missing one is asked for. */
export const SOURCE_KINDS = ["resume", "linkedin", "github", "website"] as const;
export type SourceKind = (typeof SOURCE_KINDS)[number];

/** Which profile facts count towards "complete". `field` is the sender-profile key (salary is read from the search text). */
export const JOB_FIELDS = [
  { key: "headline", field: "signature_title" },
  { key: "experience", field: "years" },
  { key: "location", field: "location" },
  { key: "timezone", field: "timezone" },
  { key: "roles", field: "roles_sought" },
  { key: "notice", field: "notice_period" },
  { key: "salary", field: "(search text)" },
] as const;
export const CUSTOMER_FIELDS = [
  { key: "company", field: "company_name" },
  { key: "sells", field: "mission | narrative" },
  { key: "to", field: "target_verticals | brief segments" },
  { key: "sender", field: "signature_name" },
  { key: "signature", field: "signature_title" },
  { key: "website", field: "domain" },
] as const;

export type Labels = { skills?: string };

export function facts(mode: Mode, p: Profile, extra: { salary: string; segments: string[]; roles?: string[] }): Fact[] {
  const make = (key: string, label: string, value: string): Fact => ({ key, label, value, missing: !value });
  if (mode === "job") {
    const years = text(p.years);
    return [
      make("headline", "Current role", text(p.signature_title)),
      make("experience", "Experience", years ? `${years} ${years === "1" ? "year" : "years"}` : ""),
      make("location", "Location", text(p.location)),
      make("timezone", "Timezone", text(p.timezone)),
      // The profile's own list, else the roles saved with the search ("Roles I want" in its text).
      make("roles", "Roles sought", (list(p.roles_sought).length ? list(p.roles_sought) : extra.roles ?? []).join(", ")),
      make("notice", "Notice period", text(p.notice_period)),
      make("salary", "Salary floor", extra.salary.trim()),
    ];
  }
  return [
    make("company", "Company", text(p.company_name)),
    make("sells", "What it sells", text(p.mission) || text(p.narrative)),
    make("to", "Who it sells to", list(p.target_verticals).join(", ") || extra.segments.join(", ")),
    make("sender", "Sender", text(p.signature_name)),
    make("signature", "Signature", text(p.signature_title)),
    make("website", "Website", text(p.domain)),
  ];
}

/** "N of M" filled, counted from the facts shown. No percentage is invented. */
export const completeness = (fs: readonly Fact[]): { filled: number; total: number; complete: boolean } => {
  const filled = fs.filter((f) => !f.missing).length;
  return { filled, total: fs.length, complete: fs.length > 0 && filled === fs.length };
};

/** Which sources a job seeker has given, as kinds (other documents never show as a chip). */
export const haveKinds = (kinds: readonly string[]): Record<SourceKind, boolean> =>
  Object.fromEntries(SOURCE_KINDS.map((k) => [k, kinds.includes(k)])) as Record<SourceKind, boolean>;

export type Missing = { label: string; target: Target };

/** The most valuable thing the profile lacks: a job seeker's résumé, LinkedIn, GitHub first; then the first empty fact. */
export function mostValuableMissing(mode: Mode, fs: readonly Fact[], have: Record<SourceKind, boolean> | null): Missing | null {
  const sender: Target = { to: "/settings", search: { tab: "sender" } };
  if (mode === "job" && have) {
    const sources: [SourceKind, string][] = [["resume", "your résumé"], ["linkedin", "your LinkedIn profile"], ["github", "your GitHub"]];
    for (const [k, label] of sources) if (!have[k]) return { label, target: sender };
  }
  const first = fs.find((f) => f.missing);
  return first ? { label: first.label.toLowerCase(), target: sender } : null;
}

export type NextInput = {
  setupDone: boolean;
  /** Notes or emails waiting in To approve. */
  review: number;
  /** LinkedIn messages waiting to be sent by hand. */
  linkedin: number;
  /** Null while the profile could not be read: that rule is skipped. */
  missing: Missing | null;
  searching: boolean;
  /** How many companies have been looked at. */
  looked: number;
  /** Plural, lower case, in the workspace's words: "intro notes" or "outreach drafts". */
  nouns: { message: string; messages: string };
};
export type Step = {
  key: "setup" | "review" | "linkedin" | "profile" | "search" | "caught_up";
  title: string;
  detail: string;
  /** The one filled button; absent when everything is caught up. */
  primary?: { label: string; target: Target };
  secondary?: { label: string; target: Target };
};

const n = (x: number, one: string, many: string) => `${x} ${x === 1 ? one : many}`;

/** The one next step, by rule, in this order. At most one primary button. */
export function nextStep(i: NextInput): Step {
  if (!i.setupDone)
    return { key: "setup", title: "Finish setup", detail: "A few answers let the engine start finding people for you.", primary: { label: "Finish setup", target: { to: "/onboarding" } } };
  if (i.review > 0)
    return {
      key: "review",
      title: `Review ${n(i.review, i.nouns.message, i.nouns.messages)}`,
      detail: "Written and waiting for your approval. Nothing is sent until you approve it.",
      primary: { label: `Review ${n(i.review, i.nouns.message, i.nouns.messages)}`, target: { to: "/review" } },
    };
  if (i.linkedin > 0)
    return {
      key: "linkedin",
      title: `Send ${n(i.linkedin, "LinkedIn message", "LinkedIn messages")}`,
      detail: "Drafted for you to paste by hand.",
      primary: { label: `Send ${n(i.linkedin, "LinkedIn message", "LinkedIn messages")}`, target: { to: "/linkedin" } },
    };
  if (i.missing)
    return {
      key: "profile",
      title: `Add ${i.missing.label}`,
      detail: "A fuller profile makes every message sound more like you.",
      primary: { label: `Add ${i.missing.label}`, target: i.missing.target },
    };
  if (!i.searching && i.looked === 0)
    return { key: "search", title: "Start a search", detail: "Nothing has been found yet.", primary: { label: "Start a search", target: { to: "/runs" } } };
  return { key: "caught_up", title: "You're all caught up", detail: "Nothing needs you right now. New work appears here as it is found.", secondary: { label: "See what was found", target: { to: "/leads" } } };
}

/** The roles a saved search lists ("Roles I want: A, B."), for a profile that does not hold them itself. */
export function rolesFromSearch(text: string | null | undefined): string[] {
  const m = /^Roles I want: (.+?)\.?$/m.exec(text ?? "");
  return m ? m[1].split(",").map((r) => r.trim()).filter(Boolean) : [];
}
