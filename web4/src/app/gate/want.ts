/**
 * What a job seeker wants, and the readable text the job search keeps it as (`icp_description`):
 * one labelled line per answer. Saved campaigns already hold this text, so the labels must not change.
 */
import type { Schemas } from "../../api/client";
import { strs } from "../../pages/onboarding/api";

export type Want = { roles: string[]; where: string[]; titles: string[]; companies: string; stages: string[]; stack: string[]; avoid: string; more: string; sizes: string[] };

export const PLACES = ["Remote", "India", "United States", "Europe", "Germany", "Netherlands", "Ireland", "United Kingdom", "France", "Spain", "Portugal", "Sweden", "Poland", "Switzerland"];
export const PLACE_LABELS: Record<string, string> = { Europe: "Europe (anywhere)" };
export const STAGES = ["Seed", "Series A", "Series B", "Series C or later"];
export const SIZES = [
  { id: "startup", label: "Start-ups", hint: "under 200 people" },
  { id: "scaleup", label: "Scale-ups", hint: "200 to 2,000" },
  { id: "large", label: "Large companies", hint: "over 2,000 or listed" },
];
export const ROLE_OPTIONS = ["Backend Engineer", "Full-stack Engineer", "Frontend Engineer", "Senior Software Engineer", "Staff Software Engineer", "Platform Engineer", "DevOps Engineer", "Site Reliability Engineer", "AI/ML Engineer", "LLM/GenAI Engineer", "Data Engineer", "Engineering Manager", "Tech Lead"];
export const TITLE_OPTIONS = ["CTO", "VP Engineering", "Head of Engineering", "Director of Engineering", "Engineering Manager", "Head of AI", "Tech Lead", "Founder", "Co-founder", "Technical Recruiter", "Talent Acquisition", "Head of Talent"];
const WRITE_TO = ["CTO", "VP Engineering", "Head of Engineering", "Founder"];
/** Starting points for the gate. They fill the form; nothing is saved until the person saves. */
export const SEEKER_STARTERS: { title: string; line: string; fill: Partial<Want> }[] = [
  {
    title: "Funded AI startups, backend, remote",
    line: "Seed to Series B. Startups building AI products.",
    fill: { roles: ["Backend Engineer"], companies: "Startups that build AI products and have raised money", stages: ["Seed", "Series A", "Series B"], where: ["Remote"], avoid: "Agencies and consultancies" },
  },
  {
    title: "Indian product startups, Bengaluru or remote",
    line: "Startups in India with their own product.",
    fill: { companies: "Startups with their own product and a team in Bengaluru, or a remote team", stages: ["Seed", "Series A", "Series B"], where: ["India", "Remote"], avoid: "Outsourcing and IT services companies" },
  },
  {
    title: "European startups hiring across borders",
    line: "Startups in Europe open to people in other countries.",
    fill: { companies: "Startups that hire engineers who live in other countries", stages: ["Seed", "Series A", "Series B"], where: ["Germany", "Netherlands", "Ireland", "Sweden", "Remote"], avoid: "Companies that hire only in their own country" },
  },
];
export const QUESTIONS = ["Are they hiring engineers now? For which roles?", "What is their technical stack?"];

/** The sizes a saved brief asks for; all of them is the same as none (any size). */
export function sizesOf(brief: unknown): string[] {
  const saved = strs((brief as { size_classes?: unknown } | null | undefined)?.size_classes);
  const known = SIZES.map((s) => s.id).filter((id) => saved.includes(id));
  return known.length === SIZES.length ? [] : known;
}

type Line = "roles" | "stack" | "companies" | "stages" | "where" | "avoid";
const LINES: [Line, string][] = [
  ["roles", "Roles I want"],
  ["stack", "My stack"],
  ["companies", "Kind of company"],
  ["stages", "Company stage"],
  ["where", "Where"],
  ["avoid", "Avoid"],
];
const OPENING = "Companies that could hire me.";

export function compose(want: Want): string {
  const answers = LINES.map(([key, label]) => {
    const value = want[key];
    const text = Array.isArray(value) ? value.join(", ") : value.replace(/\s*\n\s*/g, "; ").trim();
    return text && `${label}: ${text}.`;
  });
  return [OPENING, ...answers, want.more.trim()].filter(Boolean).join("\n");
}

/** The form for what is saved, else for what the profile says. Lines written elsewhere are kept in `more`. */
export function startOf(search: Schemas["CampaignOut"] | undefined, profile: Record<string, unknown>): Want {
  const want: Want = { roles: [], where: [], titles: search?.target_titles.length ? search.target_titles : WRITE_TO, companies: "", stages: [], stack: [], avoid: "", more: "", sizes: sizesOf(search?.icp_brief) };
  const more: string[] = [];
  for (const line of search?.icp_description?.split("\n") ?? []) {
    const found = LINES.find(([, label]) => line.startsWith(`${label}: `));
    if (!found) {
      if (line.trim() && line.trim() !== OPENING) more.push(line);
      continue;
    }
    const [key, label] = found;
    const text = line.slice(label.length + 2).replace(/\.$/, "");
    Object.assign(want, { [key]: Array.isArray(want[key]) ? text.split(", ").filter(Boolean) : text });
  }
  want.more = more.join("\n");
  if (!search?.icp_description) want.stack = strs(profile.technologies);
  if (!want.roles.length) want.roles = strs(profile.roles_sought).slice(0, 10);
  const focus = typeof profile.geographic_focus === "string" ? profile.geographic_focus.toLowerCase() : "";
  if (!want.where.length) want.where = PLACES.filter((p) => new RegExp(`\\b${p.toLowerCase()}\\b`).test(focus));
  return want;
}
