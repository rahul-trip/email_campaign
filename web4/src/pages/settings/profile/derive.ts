/** What the Settings profile form shows when the saved profile leaves a field empty. Pure, so it is tested. */
import { rolesFromSearch } from "../../today/nextStep.ts";

const LEVEL = /\b(senior|sr\.?|junior|jr\.?|lead|principal|staff|head of|associate|intern|vp|vice president|director|chief)\b\s*/gi;

/** A role without its level word ("Senior Total Rewards Manager" is "Total Rewards Manager"). */
export const withoutLevel = (role: string): string => role.replace(LEVEL, "").replace(/\s+/g, " ").trim();

/** A title without the employer it was written with ("Payroll Lead at Acme", "Payroll Lead, Acme", "Payroll Lead | Acme"). */
export const bareTitle = (title: string): string => withoutLevel(title.split(/\s+(?:at|@|\|)\s+|\s*[,|]\s*/i)[0] ?? "");

type Shape = { [key: string]: unknown };

/** The profile with roles, field and the one-sentence wish filled from what the person already gave. */
export function withDerived(profile: Shape, searchText: string | null | undefined, titles: string[] = []): Shape {
  const own = Array.isArray(profile.roles_sought) ? (profile.roles_sought as string[]).filter(Boolean) : [];
  const roles = own.length ? own : rolesFromSearch(searchText);
  const out: Shape = { ...profile };
  if (!own.length && roles.length) out.roles_sought = roles;
  const plain = roles.map(withoutLevel).filter(Boolean);
  if (!String(profile.industry ?? "").trim()) {
    const field = bareTitle(String(profile.signature_title ?? "")) || plain[0] || titles.map(bareTitle).find(Boolean) || "";
    if (field) out.industry = field;
  }
  if (!String(profile.mission ?? "").trim() && plain.length) out.mission = `I want ${plain.slice(0, 3).join(", ")} work.`;
  return out;
}

const ASKS = /(?:^|(?<=[.!?]\s))[^.!?\n]*\b(?:looks?|looking|seeks?|seeking|wants?|searching)\b[^.!?\n]*[.!?]?/gi;
const LEVELS = /\b(mid[- ]?level|mid[- ]?senior|entry[- ]?level|junior|senior|early[- ]career)\b/i;
const WORDS = (text: string): string[] => text.toLowerCase().match(/[a-z]{4,}/g) ?? [];

/**
 * A suggested "About you" when the saved one says a level or work the confirmed roles do not: the sentence is
 * replaced by one that names the roles. A proposal only (the person confirms it); null when nothing conflicts.
 */
export function aboutFromRoles(narrative: unknown, roles: string[], privateWords: string[] = []): { text: string; was: string } | null {
  const about = String(narrative ?? "");
  const plain = roles.map(withoutLevel).filter(Boolean).slice(0, 3);
  if (!about.trim() || !plain.length) return null;
  const known = new Set(plain.flatMap(WORDS));
  const stale = (about.match(ASKS) ?? []).map((x) => x.trim()).filter((sentence) => {
    if (LEVELS.test(sentence)) return true;
    const listed = /\bwork in\b(.+)/i.exec(sentence)?.[1];
    return listed !== undefined && !WORDS(listed).some((w) => known.has(w));
  });
  if (!stale.length) return null;
  const replacement = `Looks for ${plain.join(", ")} work.`;
  let text = about;
  stale.forEach((sentence, i) => {
    text = text.replace(sentence, i === 0 ? replacement : "");
  });
  return { text: withoutPrivate(text.replace(/[ \t]{2,}/g, " ").trim(), privateWords), was: stale.join(" ") };
}

const escapeRe = (word: string): string => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** The text without any sentence that names a private word (a current employer, an internal name); proposals never carry one. */
export function withoutPrivate(text: string, words: string[]): string {
  const listed = words.map((w) => w.trim()).filter((w) => w.length > 1);
  if (!listed.length) return text;
  const named = new RegExp(`(?<![\\w])(?:${listed.map(escapeRe).join("|")})(?![\\w])`, "i");
  return (text.match(/[^.!?\n]+[.!?]?\s*/g) ?? [text]).filter((sentence) => !named.test(sentence)).join("").replace(/[ \t]{2,}/g, " ").trim();
}

/** The plain words for a refused save: which field is wrong, never the engine's own message. */
const LABELS: { [key: string]: string } = {
  years: "Years of experience",
  signature_name: "Your name",
  signature_title: "Headline",
  outreach_goal: "What you want from these notes",
  industry: "Your field",
  geographic_focus: "Where you want to work",
  value_propositions: "What you offer",
  technologies: "Skills",
  target_verticals: "Kinds of company",
  case_studies: "Proof",
  roles_sought: "Roles you want",
  style_examples: "Past messages",
  avoid_companies: "Don't contact",
  private_terms: "Keep private",
  narrative: "About you",
  mission: "The work you want",
  notice_period: "Notice period",
  overlap_hours: "Overlap hours",
  location: "Where you live",
  timezone: "Time zone",
};

/** "Headline is too long (max 200 characters)": each refused field by name, with the limit the server gave. */
export function refusedFields(fields: { field: string; message: string }[]): string | null {
  const lines: string[] = [];
  for (const f of fields) {
    const label = LABELS[f.field.split(".")[0]];
    if (!label) continue;
    const limit = /at most (\d+) (character|item)/i.exec(f.message);
    const line = limit ? (limit[2].toLowerCase() === "character" ? `${label} is too long (max ${limit[1]} characters)` : `${label} has too many items (max ${limit[1]})`) : `${label} is not a valid value`;
    if (!lines.includes(line)) lines.push(line);
  }
  return lines.length ? `${lines.join(". ")}.` : null;
}

/** The profile fields a refusal names, for dropping what was typed in them. */
export const refusedKeys = (fields: { field: string }[]): string[] => [...new Set(fields.map((f) => f.field.split(".")[0]).filter((k) => k in LABELS))];
