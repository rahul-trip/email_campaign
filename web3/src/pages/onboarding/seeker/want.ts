/**
 * What a job seeker wants, and the readable text it is saved as. The job search keeps one text
 * (`icp_description`), so each answer is a labelled line: people can read it, the model that
 * writes the brief can too, and the form can be filled from it again.
 */
import type { Schemas } from "../../../api/client";
import { sizeClasses, type SizeClass } from "../../../ui/CompanySize";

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
