/**
 * One workspace, one mode. Shared components never write a domain noun: they ask this dictionary.
 * A workspace's kind is fixed when it is made (`seller` or `job_seeker`), so the mode is too, and
 * job targets and B2B prospects never share a queue.
 */
import type { Schemas } from "../api/client";

export type Mode = "job" | "customer";
type Kind = Schemas["WorkspaceKind"];

export const modeOf = (kind?: Kind | null): Mode => (kind === "job_seeker" ? "job" : "customer");

export type Words = {
  /** The badge in the top bar. */
  name: string;
  /** What the person writes down about who to look for. */
  criteria: string;
  /** The phone and tight-spot label for the criteria page. */
  criteriaShort: string;
  record: string;
  records: string;
  contact: string;
  score: string;
  message: string;
  messages: string;
  /** The four fixed facts every card shows, in order. */
  slots: readonly [string, string, string, string];
  /** What a person still has to do, in the sidebar. */
  toApprove: string;
  needsYou: string;
  searches: string;
  /** The first page: the route stays /today-style "/", only the name differs. */
  home: string;
  /** The other menu names that are not already a noun above. */
  linkedin: string;
  jobs: string;
  next: string;
  reports: string;
  /** The list of every record, as the menu and its page name it. */
  leads: string;
};

export const DICTIONARY: Record<Mode, Words> = {
  job: {
    name: "Job Search",
    criteria: "Ideal role",
    criteriaShort: "Ideal role",
    record: "Company",
    records: "Companies",
    contact: "Hiring manager",
    score: "Fit score",
    message: "Intro note",
    messages: "Intro notes",
    slots: ["Role focus", "Remote / timezone", "Salary / stage", "Hiring signal"],
    toApprove: "@Email",
    needsYou: "Your call",
    searches: "Discover",
    home: "Your desk",
    linkedin: "@Connect",
    jobs: "Open roles",
    next: "Game plan",
    reports: "Scoreboard",
    leads: "Target Companies",
  },
  customer: {
    name: "Customer Search",
    criteria: "Ideal Customer Profile",
    criteriaShort: "ICP",
    record: "Company",
    records: "Companies",
    contact: "Decision-maker",
    score: "Fit score",
    message: "Outreach draft",
    messages: "Outreach drafts",
    slots: ["Size / stage", "Buying signal", "Email", "Customer fit (ICP)"],
    toApprove: "@Email",
    needsYou: "Your call",
    searches: "Prospect",
    home: "Your desk",
    linkedin: "@Connect",
    jobs: "Buying signals",
    next: "Game plan",
    reports: "Scoreboard",
    leads: "Target Companies",
  },
};

/** "1 draft", "3 drafts". */
export const count = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

/** The word with its article: "a company", "an outreach draft", "an intro note". */
export const a = (word: string): string => `${/^[aeio]/i.test(word) ? "an" : "a"} ${word}`;
export const A = (word: string): string => `${/^[aeio]/i.test(word) ? "An" : "A"} ${word}`;
