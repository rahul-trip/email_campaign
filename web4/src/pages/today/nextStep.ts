/**
 * The Today welcome's rules, with no I/O: the greeting, the profile snapshot's facts, how complete the
 * profile is, and the one next step. Kept apart from the component so each is unit-tested.
 */

export type Mode = "job" | "customer";
export type Profile = Record<string, unknown>;

/** Where a link goes. Paths are the app's own (`/onboarding`, `/review`, ...). */
export type Target = { to: string; search?: Record<string, string> };

export type Fact = { key: string; label: string; value: string; missing: boolean; /** Not needed for the search to work: shown as "Optional", never "Needs check". */ optional?: boolean };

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
      { ...make("salary", "Salary floor", extra.salary.trim()), optional: true },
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
  const total = fs.filter((f) => !f.missing || !f.optional).length;
  return { filled, total, complete: total > 0 && filled === total };
};

/** Which sources a job seeker has given, as kinds (other documents never show as a chip). */
export const haveKinds = (kinds: readonly string[]): Record<SourceKind, boolean> =>
  Object.fromEntries(SOURCE_KINDS.map((k) => [k, kinds.includes(k)])) as Record<SourceKind, boolean>;

const KIND_WORDS: Record<SourceKind, string> = { resume: "résumé", linkedin: "LinkedIn profile", github: "GitHub", website: "website" };

/** The job seeker's sources in plain words: which are read, and what to add next. A résumé alone is enough; otherwise two kinds. */
export function sourcesNote(have: Record<SourceKind, boolean>): string {
  const read = SOURCE_KINDS.filter((k) => have[k]).map((k) => KIND_WORDS[k]);
  if (have.resume) return `Read: ${read.join(", ")}. A résumé alone is enough; more makes the notes more specific.`;
  if (read.length >= 2) return `Read: ${read.join(" and ")}. That is enough; a résumé would make the notes more specific.`;
  if (read.length === 1) return `Read: your ${read[0]}. Add your résumé, or one more of LinkedIn, GitHub or your website.`;
  return "Nothing read yet. Add your résumé, or two of LinkedIn, GitHub and your website.";
}

export type Missing ={ label: string; target: Target };

/** The most valuable thing the profile lacks: a job seeker's résumé, LinkedIn, GitHub first; then the first empty fact. */
export function mostValuableMissing(mode: Mode, fs: readonly Fact[], have: Record<SourceKind, boolean> | null): Missing | null {
  const sender: Target = { to: "/settings", search: { tab: "sender" } };
  if (mode === "job" && have) {
    const sources: [SourceKind, string][] = [["resume", "your résumé"], ["linkedin", "your LinkedIn profile"], ["github", "your GitHub"]];
    for (const [k, label] of sources) if (!have[k]) return { label, target: sender };
  }
  const first = fs.find((f) => f.missing && !f.optional);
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
  /** A seller's own checks (left out for a job seeker): the order is brief, targets or first search, mailbox. */
  seller?: { briefMissing: boolean; targets: number; mailbox: "none" | "broken" | "ok" | undefined };
};
export type Step = {
  key: "setup" | "review" | "linkedin" | "brief" | "profile" | "search" | "mailbox" | "caught_up";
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
  if (i.seller?.briefMissing)
    return {
      key: "brief",
      title: "Write your Ideal Customer Profile (ICP)",
      detail: "It says who to look for. Searches and the fit score read it.",
      primary: { label: "Write your Ideal Customer Profile (ICP)", target: { to: "/campaigns" } },
    };
  if (i.missing)
    return {
      key: "profile",
      title: `Add ${i.missing.label}`,
      detail: "A fuller profile makes every message sound more like you.",
      primary: { label: `Add ${i.missing.label}`, target: i.missing.target },
    };
  if (!i.searching && i.looked === 0) {
    if (i.seller)
      return {
        key: "search",
        title: "Add targets or run your first search",
        detail: "Add the companies you already have in mind, or let a search find accounts that fit.",
        primary: { label: "Run your first search", target: { to: "/runs" } },
        secondary: { label: "Add targets", target: { to: "/targets" } },
      };
    return { key: "search", title: "Start a search", detail: "Nothing has been found yet.", primary: { label: "Start a search", target: { to: "/runs" } } };
  }
  if (i.seller && i.seller.mailbox && i.seller.mailbox !== "ok")
    return {
      key: "mailbox",
      title: i.seller.mailbox === "none" ? "Connect your mailbox" : "Reconnect your mailbox",
      detail: `Approved ${i.nouns.messages} are saved as drafts in your mailbox. Nothing is sent without you.`,
      primary: { label: i.seller.mailbox === "none" ? "Connect mailbox" : "Reconnect mailbox", target: { to: "/settings", search: { tab: "mailboxes" } } },
    };
  return { key: "caught_up", title: "You're all caught up", detail: "Nothing needs you right now. New work appears here as it is found.", secondary: { label: "See what was found", target: { to: "/leads" } } };
}

/** The roles a saved search lists ("Roles I want: A, B."), for a profile that does not hold them itself. */
export function rolesFromSearch(text: string | null | undefined): string[] {
  const m = /^Roles I want: (.+?)\.?$/m.exec(text ?? "");
  return m ? m[1].split(",").map((r) => r.trim()).filter(Boolean) : [];
}

/** The roles a job seeker's search holds: those in its text, else the titles it writes to (a search made on the
 * Roles step lists them only as titles, so a profile with no roles of its own is not "missing" them). */
export function rolesOfSearch(text: string | null | undefined, titles: readonly string[] | null | undefined): string[] {
  const listed = rolesFromSearch(text);
  return listed.length ? listed : (titles ?? []).map((t) => t.trim()).filter(Boolean);
}
