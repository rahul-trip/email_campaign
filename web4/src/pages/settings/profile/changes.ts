/**
 * A job seeker's profile changes, from a pasted chat-assistant answer or from "Draft my profile
 * again": which fields would change, from what to what. Nothing here saves; the person ticks the
 * rows and only those are sent (PUT /api/settings/sender-profile).
 */

import { splitList } from "../../../lib/lists.ts";
import { readLoose, ReadError } from "./lenient.ts";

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

export type Read = { profile: Profile; unknown: string[]; errors: { key: string; message: string }[]; notes: string[] };

const stripTags = (t: string) => t.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();

/** One known key's value in the shape the profile takes, or an Error saying what is wrong. */
function fit(key: string, value: unknown, want: unknown, notes: string[]): unknown {
  const name = `“${label(key)}”`;
  if (key === "years") {
    const n = typeof value === "string" ? (/\d/.test(value) ? Number(value.replace(/[^\d.]/g, "")) : NaN) : value;
    if (typeof n !== "number" || !Number.isInteger(n) || n < 0 || n > 60) throw new Error(`${name} must be a whole number from 0 to 60.`);
    return n;
  }
  if (Array.isArray(want) || key === "avoid_companies" || key === "private_terms") {
    const objects = key === "avoid_companies" || key === "private_terms" || (Array.isArray(want) && typeof want[0] === "object" && want[0] !== null);
    const list = typeof value === "string" ? splitList(value).items : value;
    if (!Array.isArray(list)) throw new Error(`${name} must be a list.`);
    if (objects) {
      return list.map((v) => {
        if (v && typeof v === "object") return v;
        if (key === "avoid_companies" && typeof v === "string") return { name: stripTags(v), avoid: true };
        throw new Error(`${name} needs each entry written as the prompt's example shows.`);
      });
    }
    const flat = list.flatMap((v) => (typeof v === "string" ? [v] : typeof v === "number" ? [String(v)] : [null]));
    if (flat.includes(null)) throw new Error(`${name} must be a list of text.`);
    const kept = (flat as string[]).map(stripTags).filter(Boolean);
    const seen = new Set<string>();
    const out = kept.filter((v) => !seen.has(v.toLowerCase()) && (seen.add(v.toLowerCase()), true));
    if (out.length < kept.length) notes.push(`${name}: repeated items were dropped.`);
    return out;
  }
  const text = Array.isArray(value) && value.every((v) => typeof v === "string") ? value.join(", ") : typeof value === "number" ? String(value) : value;
  if (typeof text !== "string") throw new Error(`${name} must be text.`);
  const plain = stripTags(text);
  if (key === "greeting" && plain) {
    const g = GREETINGS.find((x) => x.toLowerCase() === plain.replace(/[^a-z]/gi, "").toLowerCase());
    if (!g) throw new Error("Greeting must be Hi, Hello or Dear.");
    return g;
  }
  return plain;
}

/**
 * Read a pasted answer as the profile file, leniently (see lenient.ts). Wrong values are reported
 * per key and left out; unknown keys are listed and ignored. Throws one plain sentence only when
 * the answer cannot be read at all. `template` is the server's file.
 */
export function readAnswer(text: string, template: Profile): Read {
  if (!text.trim()) throw new Error("Paste the answer first.");
  let parsed: unknown;
  try {
    parsed = readLoose(text);
  } catch (e) {
    throw new Error(e instanceof ReadError ? `${e.message}. Paste the answer again, from { to }.` : "That answer could not be read.");
  }
  const known = (o: object) => Object.keys(o).filter((k) => k in template).length;
  for (let depth = 0; depth < 3; depth++) {
    if (Array.isArray(parsed)) {
      const objs = parsed.filter((v) => v && typeof v === "object" && !Array.isArray(v));
      if (objs.length !== 1) throw new Error("The answer is a list. Send one JSON object with the profile fields.");
      parsed = objs[0];
    }
    const o = parsed as Profile;
    if (known(o)) break;
    const inner = Object.values(o).filter((v) => v && typeof v === "object");
    if (inner.length !== 1) break;
    parsed = inner[0];
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) throw new Error("The answer must be one JSON object, like the one in the prompt.");
  const answer = parsed as Profile;
  const out: Read = { profile: {}, unknown: [], errors: [], notes: [] };
  for (const [key, value] of Object.entries(answer)) {
    if (key === "reviewed_at") continue;
    if (!(key in template)) {
      out.unknown.push(key);
      continue;
    }
    if (value === null) continue;
    try {
      out.profile[key] = fit(key, value, template[key], out.notes);
    } catch (e) {
      out.errors.push({ key, message: (e as Error).message });
    }
  }
  return out;
}

/** The profile from an answer, or an Error in plain words when nothing in it can be used. */
export function parseAnswer(text: string, template: Profile): Profile {
  const r = readAnswer(text, template);
  if (!Object.keys(r.profile).length && r.errors.length) throw new Error(r.errors.map((e) => e.message).join(" "));
  if (!Object.keys(r.profile).length && r.unknown.length) throw new Error(`These are not profile fields: ${r.unknown.join(", ")}. Keep the keys from the prompt.`);
  return r.profile;
}

/** A line for what was ignored or refused in an answer, or "". */
export function readNote(r: Read): string {
  const parts = [...r.errors.map((e) => e.message), ...r.notes];
  if (r.unknown.length) parts.push(`Ignored (not profile fields): ${r.unknown.join(", ")}.`);
  return parts.join(" ");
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

/** The prompt a person copies into their own chat assistant, with the profile as it is now. */
export function promptFor(template: Profile, links: string[]): string {
  const kinds = Object.entries(template)
    .filter(([k]) => k !== "reviewed_at")
    .map(([k, v]) => `${k}: ${k === "years" ? "whole number 0-60" : k === "greeting" ? "Hi, Hello or Dear" : Array.isArray(v) ? (v.some((x) => x && typeof x === "object") ? "list of objects shaped like the current ones" : "list of strings") : "text"}`);
  return [
    "Update my job-seeker profile from my résumé" + (links.length ? " and these links:" : " (attached)."),
    ...links.map((l) => `- ${l}`),
    "",
    "Reply with ONLY one JSON object: no words before or after, no markdown fences, no comments, no trailing commas, double quotes, plain text with no HTML.",
    "- Include only the keys you want to change or fill in. Leave out every key that stays as it is.",
    "- Use only what my résumé and links say. Never invent a fact, number or name. When unsure, leave the key out.",
    "- Keys and types:",
    ...kinds.map((k) => `  ${k}`),
    "- Keep each list item short, one fact per item.",
    "",
    'Example: {"signature_title": "Backend engineer", "years": 6, "technologies": ["Python", "PostgreSQL"]}',
    "",
    "My profile now:",
    JSON.stringify(template, null, 2),
  ].join("\n");
}
