/**
 * A job seeker's profile changes, from a pasted chat-assistant answer or from "Draft my profile
 * again": which fields would change, from what to what. Nothing here saves; the person ticks the
 * rows and only those are sent (PUT /api/settings/sender-profile).
 */

export type Profile = { [key: string]: unknown };
export type Change = { key: string; label: string; now: unknown; next: unknown };

/** Short names for the profile's keys, in a job seeker's words. A key not listed shows as itself. */
const LABELS: { [key: string]: string } = {
  signature_name: "Name",
  signature_title: "Headline",
  location: "Where you live",
  years: "Years of experience",
  notice_period: "Notice period",
  timezone: "Your timezone",
  overlap_hours: "Timezone overlap",
  roles_sought: "Roles you want",
  geographic_focus: "Open to",
  technologies: "Skills and tools",
  case_studies: "Work you can show",
  target_verticals: "Industries you like",
  value_propositions: "What you offer",
  narrative: "About you",
  outreach_goal: "What you want from notes",
  greeting: "Greeting",
  style_examples: "Past notes",
  company_name: "Company",
  domain: "Website",
  industry: "Industry",
  mission: "Mission",
  legal_name: "Legal name",
  postal_address: "Postal address",
  registration_details: "Registration details",
  contact_info: "Contact details",
  avoid_companies: "Don't contact",
  private_terms: "Keep private",
};
export const label = (key: string) => LABELS[key] ?? key.replaceAll("_", " ");

const GREETINGS = ["Hi", "Hello", "Dear"];

/** Empty: nothing said, so it never replaces what is saved. */
const blank = (value: unknown) => value === null || value === undefined || (typeof value === "string" && value.trim() === "") || (Array.isArray(value) && value.length === 0);

const same = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

/** The rows that would change: every key with a value that differs from the saved one. */
export function diff(current: Profile, proposed: Profile, order: string[]): Change[] {
  const keys = [...order.filter((k) => k in proposed), ...Object.keys(proposed).filter((k) => !order.includes(k))];
  return keys
    .filter((key) => key !== "reviewed_at" && !blank(proposed[key]))
    .map((key) => ({ key, label: label(key), now: current[key], next: typeof proposed[key] === "string" ? (proposed[key] as string).trim() : proposed[key] }))
    .filter((c) => !same(blank(c.now) ? null : c.now, c.next));
}

/**
 * Read a pasted answer as the profile file. Returns the object, or throws an Error with one plain
 * sentence. `template` is the server's file: its keys and the kind of value each one takes.
 */
export function parseAnswer(text: string, template: Profile): Profile {
  const trimmed = text
    .trim()
    .replace(/^```[a-z]*\s*/i, "")
    .replace(/\s*```$/, "")
    .trim();
  if (!trimmed) throw new Error("Paste the answer first.");
  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    throw new Error("That is not the profile JSON. Paste only the answer's JSON, from { to }.");
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) throw new Error("The answer must be one JSON object, like the one in the prompt.");
  const answer = parsed as Profile;
  const unknown = Object.keys(answer).filter((k) => !(k in template) && k !== "reviewed_at");
  if (unknown.length) throw new Error(`These are not profile fields: ${unknown.join(", ")}. Keep the keys from the prompt.`);
  for (const [key, value] of Object.entries(answer)) {
    if (value === null || key === "reviewed_at") continue;
    const want = template[key];
    if (key === "years") {
      if (typeof value !== "number" || !Number.isInteger(value) || value < 0 || value > 60) throw new Error("Years of experience must be a whole number from 0 to 60.");
    } else if (Array.isArray(want)) {
      if (!Array.isArray(value) || value.some((v) => typeof v !== "string")) throw new Error(`“${label(key)}” must be a list of text.`);
    } else if (typeof value !== "string") {
      throw new Error(`“${label(key)}” must be text.`);
    } else if (key === "greeting" && value.trim() && !GREETINGS.includes(value.trim())) {
      throw new Error("Greeting must be Hi, Hello or Dear.");
    }
  }
  return answer;
}

/** One item of a list: the private lists hold objects. */
function entry(item: unknown): string {
  if (!item || typeof item !== "object") return String(item);
  const v = item as { name?: string; avoid?: boolean; term?: string; safe_phrase?: string };
  return v.term ? `${v.term} (say: ${v.safe_phrase ?? ""})` : `${v.name ?? ""}${v.avoid === false ? " (may contact)" : ""}`;
}

/** A value as one line for the table: lists joined, empty as "Not known". */
export function show(value: unknown): string {
  if (blank(value)) return "Not known";
  if (Array.isArray(value)) return value.map(entry).join(", ");
  return String(value);
}

/** The prompt a person copies into their own chat assistant, with the profile file in it. */
export function promptFor(template: Profile, links: string[]): string {
  return [
    "Fill in my job-seeker profile as JSON. I will attach my résumé" + (links.length ? ", and these are my links:" : "."),
    ...links.map((l) => `- ${l}`),
    "",
    "Rules:",
    "- Answer with only the JSON object below: the same keys, nothing before or after it.",
    "- Use only what my résumé and links say. Never invent a fact, a number or a name.",
    "- Leave a value empty (\"\", [] or null) when you do not know it.",
    "- \"years\" is a whole number. \"greeting\" is Hi, Hello or Dear.",
    "- Keep lists short: one item per entry.",
    "",
    "The profile as it is now:",
    JSON.stringify(template, null, 2),
  ].join("\n");
}
