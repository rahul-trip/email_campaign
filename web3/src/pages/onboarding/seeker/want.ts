/**
 * What a job seeker wants, and the readable text it is saved as. The job search keeps one text
 * (`icp_description`), so each answer is a labelled line: people can read it, the model that
 * writes the brief can too, and the form can be filled from it again.
 */
import type { Schemas } from "../../../api/client";
import { sizeClasses, type SizeClass } from "../../../ui/CompanySize";
import type { PickGroup } from "../../../ui/PickMany";
import { jobTitles } from "../../../lib/jobTitle";

export type Want = { roles: string[]; stack: string[]; companies: string; stages: string[]; where: string[]; titles: string[]; avoid: string; more: string; sizes: SizeClass[] };

/** How a place is shown where it differs from what is saved. */
export const PLACE_LABELS: Record<string, string> = { Europe: "Europe (anywhere)" };
export const STAGES = ["Seed", "Series A", "Series B", "Series C or later"];
export const PLACES = ["Remote", "India", "United States", "Europe", "Germany", "Netherlands", "Ireland", "United Kingdom", "France", "Spain", "Portugal", "Sweden", "Poland", "Switzerland"];
/** The places named in a person's own words ("Remote, or Bengaluru, India"), to start the pills from. */
export function placesIn(text: string): string[] {
  const words = text.toLowerCase();
  return PLACES.filter((place) => new RegExp(`\\b${place.toLowerCase()}\\b`).test(words));
}
export const WRITE_TO = ["CTO", "VP Engineering", "Head of Engineering", "Founder"];

/** Roles a person may want, grouped for the picker; the profile's own come first (`roleGroups`). */
const ROLES: PickGroup[] = [
  { label: "Engineering", options: ["Backend Engineer", "Full-stack Engineer", "Frontend Engineer", "Senior Software Engineer", "Staff Software Engineer", "Platform Engineer", "DevOps Engineer", "Site Reliability Engineer"] },
  { label: "AI & data", options: ["AI/ML Engineer", "LLM/GenAI Engineer", "Data Engineer"] },
  { label: "Leadership", options: ["Engineering Manager", "Tech Lead"] },
];
/** The profile's headline and drafted roles, only those that read as job titles (`looksLikeJobTitle`). */
export function ownRoles(profile: { signature_title?: unknown; roles_sought?: unknown } | undefined): string[] {
  return jobTitles([typeof profile?.signature_title === "string" ? profile.signature_title : "", ...(Array.isArray(profile?.roles_sought) ? profile.roles_sought.map(String) : [])].map((r) => r.trim()).filter(Boolean));
}
/** The profile's own roles first, then the common ones (Settings and the profile form; Check and confirm offers the person's own line of work instead). */
export function roleGroups(profile: { signature_title?: unknown; roles_sought?: unknown } | undefined): PickGroup[] {
  const own = ownRoles(profile);
  return own.length ? [{ label: "From your profile", options: own }, ...ROLES] : ROLES;
}
/** Who to write to at a company, grouped for the picker. */
export const TITLE_GROUPS: PickGroup[] = [
  { label: "Engineering leaders", options: ["CTO", "VP Engineering", "Head of Engineering", "Director of Engineering", "Engineering Manager", "Head of AI", "Tech Lead"] },
  { label: "Founders", options: ["Founder", "Co-founder"] },
  { label: "Recruiting", options: ["Technical Recruiter", "Talent Acquisition", "Head of Talent"] },
];
export const QUESTIONS = ["Are they hiring engineers now? For which roles?", "What is their technical stack?"];

/** One-click starting points, on setup step 4 and on the gate. They fill the form; nothing is saved until the person saves. */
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

const LINES: [keyof Want, string][] = [
  ["roles", "Roles I want"],
  ["stack", "My stack"],
  ["companies", "Kind of company"],
  ["stages", "Company stage"],
  ["where", "Where"],
  ["avoid", "Avoid"],
];
const OPENING = "Companies that could hire me.";

const oneLine = (text: string) => text.replace(/\s*\n\s*/g, "; ").trim();

export function compose(want: Want): string {
  const answers = LINES.map(([key, label]) => {
    const value = want[key];
    const text = Array.isArray(value) ? value.join(", ") : oneLine(value);
    return text && `${label}: ${text}.`;
  });
  return [OPENING, ...answers, want.more.trim()].filter(Boolean).join("\n");
}

/** The form for what is saved. Text written elsewhere (or lines added by hand) is kept in `more`. */
export function parse(search: Schemas["CampaignOut"] | undefined, profile: Record<string, unknown> | undefined): Want {
  const words = (key: string) => (Array.isArray(profile?.[key]) ? (profile[key] as unknown[]).map(String) : []);
  const want: Want = { roles: [], stack: [], companies: "", stages: [], where: [], titles: search?.target_titles.length ? search.target_titles : WRITE_TO, avoid: "", more: "", sizes: sizeClasses(search?.icp_brief) };
  if (!search?.icp_description) return { ...want, roles: words("roles_sought"), stack: words("technologies") };
  const more: string[] = [];
  for (const line of search.icp_description.split("\n")) {
    const found = LINES.find(([, label]) => line.startsWith(`${label}: `));
    if (!found) {
      if (line.trim() && line.trim() !== OPENING) more.push(line);
      continue;
    }
    const text = line.slice(found[1].length + 2).replace(/\.$/, "");
    if (Array.isArray(want[found[0]])) Object.assign(want, { [found[0]]: text.split(", ").filter(Boolean) });
    else Object.assign(want, { [found[0]]: text });
  }
  return { ...want, more: more.join("\n") };
}
