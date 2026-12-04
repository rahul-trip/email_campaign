/**
 * "Use your own chat assistant": the prompt a job seeker gives ChatGPT, Claude or Gemini to fill
 * their profile, and the check of the JSON it gives back. The keys are those of the profile file
 * (`GET /api/settings/sender-profile/template` for a job seeker), so no new format is made here.
 * The JSON only fills the form: the person still checks it, ticks and saves.
 */

/** The job seeker's keys, in the profile file's names, with what each one means. */
export const PROFILE_KEYS: { key: string; type: "text" | "list" | "years"; means: string }[] = [
  { key: "signature_name", type: "text", means: "your full name, as it ends every note" },
  { key: "signature_title", type: "text", means: "your headline, e.g. Senior Backend Engineer" },
  { key: "years", type: "years", means: "whole years of work experience, a number from 0 to 60, or null" },
  { key: "location", type: "text", means: "where you live now, e.g. Pune, India" },
  { key: "narrative", type: "text", means: "what you do, in a few plain sentences" },
  { key: "case_studies", type: "list", means: "achievements you can show, one per item; numbers only if the source gives them" },
  { key: "technologies", type: "list", means: "skills and tools, one per item" },
  { key: "roles_sought", type: "list", means: "roles you want next, at most 10" },
  { key: "geographic_focus", type: "text", means: "where you want to work, in your words" },
  { key: "notice_period", type: "text", means: "your notice period, e.g. 30 days" },
  { key: "overlap_hours", type: "text", means: "hours your day overlaps a team's, e.g. 4 hours with UK time" },
  { key: "outreach_goal", type: "text", means: "what you want from a note, e.g. a short call with the engineering team" },
  { key: "industry", type: "text", means: "your field, e.g. payments infrastructure" },
  { key: "mission", type: "text", means: "the work you want, in one sentence" },
  { key: "value_propositions", type: "list", means: "your strengths, one per item" },
  { key: "target_verticals", type: "list", means: "industries you know or want" },
];

/** Keys of the profile file that a job seeker's form does not use: accepted and left alone. */
const OTHER_FILE_KEYS = new Set(["legal_name", "company_name", "domain", "postal_address", "registration_details", "contact_info", "greeting", "style_examples"]);

export const MAX_JSON_BYTES = 100 * 1024;

const empty = (type: string) => (type === "list" ? "[]" : type === "years" ? "null" : '""');

/** The prompt, ready to paste into a chat assistant. */
export const PROFILE_PROMPT = [
  "Fill in my job-seeker profile as JSON. I will paste my résumé or LinkedIn text, or tell you about myself.",
  "",
  "Rules:",
  "- Use ONLY what I tell you or what is in the text I paste. Never guess or invent anything: no made-up numbers, employers, dates or skills.",
  "- Leave a field empty (\"\" or [] or null) when you do not know it.",
  "- Answer with the JSON only: no other text, no code fences.",
  "",
  "The JSON has exactly these keys:",
  ...PROFILE_KEYS.map((k) => `- "${k.key}" (${k.type === "list" ? "list of strings" : k.type === "years" ? "number or null" : "string"}): ${k.means}`),
  "",
  "Start from this:",
  `{${PROFILE_KEYS.map((k) => `"${k.key}": ${empty(k.type)}`).join(", ")}}`,
].join("\n");

export type ReadJson = { fields: Record<string, string | string[] | number | null>; ignored: string[]; errors: Record<string, string> };

/** Check the JSON an assistant gave back. Nothing in it is run; only values of the right type are kept. */
export function readProfileJson(text: string): ReadJson {
  const out: ReadJson = { fields: {}, ignored: [], errors: {} };
  if (new Blob([text]).size > MAX_JSON_BYTES) {
    out.errors._ = "This is larger than 100 KB. A profile is much smaller: paste only the JSON.";
    return out;
  }
  let data: unknown;
  try {
    // An assistant may wrap it in ``` fences despite the prompt.
    data = JSON.parse(text.trim().replace(/^```(?:json)?\s*/i, "").replace(/```\s*$/, ""));
  } catch {
    out.errors._ = "This is not valid JSON. Copy the assistant's whole answer, from { to }.";
    return out;
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    out.errors._ = "The JSON must be one object, like {\"signature_name\": \"…\"}.";
    return out;
  }
  const known = new Map(PROFILE_KEYS.map((k) => [k.key, k.type]));
  for (const [key, value] of Object.entries(data as Record<string, unknown>)) {
    const type = known.get(key);
    if (!type) {
      if (!OTHER_FILE_KEYS.has(key)) out.ignored.push(key);
      continue;
    }
    if (type === "text") {
      if (value === null || value === "") continue;
      if (typeof value !== "string") out.errors[key] = "should be text";
      else out.fields[key] = value.trim().slice(0, 8000);
    } else if (type === "list") {
      if (value === null) continue;
      if (!Array.isArray(value) || value.some((v) => typeof v !== "string")) out.errors[key] = "should be a list of text";
      else if (value.length) out.fields[key] = (value as string[]).map((v) => v.trim()).filter(Boolean).slice(0, 30);
    } else {
      if (value === null || value === "") continue;
      const n = typeof value === "string" && /^\d{1,2}$/.test(value.trim()) ? Number(value) : value;
      if (typeof n !== "number" || !Number.isInteger(n) || n < 0 || n > 60) out.errors[key] = "should be a whole number from 0 to 60";
      else out.fields[key] = n;
    }
  }
  return out;
}
