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

/** The plain words for a refused save: which field is wrong, never the engine's own message. */
const LABELS: { [key: string]: string } = {
  years: "Years of experience",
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

export function refusedFields(fields: { field: string; message: string }[]): string | null {
  const names = [...new Set(fields.map((f) => LABELS[f.field.split(".")[0]]).filter(Boolean))];
  if (!names.length) return null;
  return `Check ${names.join(", ")}: something there is too long, too many, or not a valid value.`;
}
