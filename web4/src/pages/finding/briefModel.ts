/** The brief as the API holds it (outbound/domain/brief.py), and the few judgements the page makes from it. */
import type { Schemas } from "../../api/client";
import type { Specificity } from "../../ui/Meter";

export type Campaign = Schemas["CampaignOut"];
export type Criterion = { text: string; weight: number };
export type Brief = Record<string, unknown> & { summary?: string; company_type?: string; size_range?: string; founded_after?: number | null; must_haves?: { text: string; weight?: number }[] };

/** One label per brief field, shared by setup and the Brief page so a field reads the same in both. */
export const BRIEF_LABELS = { segments: "Kinds of company", keywords: "What they do" } as const;

export const COMPANY_TYPES = [
  { value: "any", label: "Any" },
  { value: "startup", label: "Start-ups" },
  { value: "sme", label: "Small and mid-sized" },
  { value: "enterprise", label: "Enterprises" },
  { value: "public_sector", label: "Public sector" },
] as const;
export type CompanyType = (typeof COMPANY_TYPES)[number]["value"];

export const SIZE_CLASSES = [
  { value: "startup", label: "Start-ups", hint: "Fewer than 200 people" },
  { value: "scaleup", label: "Scale-ups", hint: "200 to 2,000 people" },
  { value: "large", label: "Large companies", hint: "More than 2,000 people or listed" },
] as const;

export const WEIGHTS = [
  { value: "1", label: "Helps" },
  { value: "2", label: "Matters" },
  { value: "3", label: "Essential" },
] as const;

export const LIST_KEYS = ["keywords", "segments", "regions", "disqualifiers", "buying_signals", "source_hints", "funding_stages", "industry_codes", "seed_companies"] as const;
export type ListKey = (typeof LIST_KEYS)[number];

export type Form = {
  name: string;
  summary: string;
  titles: string[];
  icp: string;
  minFit: number;
  questions: string[];
  companyType: CompanyType;
  sizeRange: string;
  sizeClasses: string[];
  remote: boolean;
  foundedAfter: string;
  mustHaves: Criterion[];
  lists: Record<ListKey, string[]>;
};

const strings = (v: unknown): string[] => (Array.isArray(v) ? v.map(String).filter(Boolean) : []);

export function toForm(c: Campaign): Form {
  const brief = (c.icp_brief ?? {}) as Brief;
  return {
    name: c.name,
    summary: String(brief.summary ?? ""),
    titles: c.target_titles,
    icp: c.icp_description ?? "",
    minFit: c.min_fit_score,
    questions: c.research_questions,
    companyType: (COMPANY_TYPES.some((t) => t.value === brief.company_type) ? brief.company_type : "any") as CompanyType,
    sizeRange: String(brief.size_range ?? ""),
    sizeClasses: strings(brief.size_classes),
    remote: brief.remote === true,
    foundedAfter: brief.founded_after ? String(brief.founded_after) : "",
    mustHaves: (brief.must_haves ?? []).map((m) => ({ text: m.text, weight: m.weight && m.weight >= 1 && m.weight <= 3 ? m.weight : 1 })),
    lists: Object.fromEntries(LIST_KEYS.map((k) => [k, strings(brief[k])])) as Record<ListKey, string[]>,
  };
}

/** The PATCH body. Brief keys this page does not edit are kept as they were. */
export function toBody(form: Form, c: Campaign) {
  const old = (c.icp_brief ?? {}) as Brief;
  return {
    name: form.name.trim(),
    target_titles: form.titles,
    icp_description: form.icp.trim() || null,
    min_fit_score: Math.min(100, Math.max(0, Math.round(form.minFit) || 0)),
    research_questions: form.questions,
    icp_brief: {
      ...old,
      summary: form.summary.trim(),
      company_type: form.companyType,
      size_range: form.sizeRange.trim(),
      size_classes: form.sizeClasses,
      remote: form.remote,
      founded_after: Number.parseInt(form.foundedAfter, 10) || null,
      must_haves: form.mustHaves.filter((m) => m.text.trim()).map((m) => ({ text: m.text.trim(), weight: m.weight })),
      ...form.lists,
    },
  };
}

export const sameForm = (a: Form, b: Form) => JSON.stringify(a) === JSON.stringify(b);

/**
 * A rough guide from how much of the brief is filled in. The server does not count how many
 * companies match, so this never claims a number of companies.
 */
export function specificity(form: Form): { level: Specificity; note: string } {
  const l = form.lists;
  const filled = [
    form.summary.trim(),
    l.keywords.length || l.segments.length,
    l.regions.length || form.remote,
    form.sizeRange.trim() || form.sizeClasses.length,
    form.companyType !== "any",
    form.mustHaves.length,
    l.buying_signals.length,
    l.disqualifiers.length,
  ].filter(Boolean).length;
  const essential = form.mustHaves.filter((m) => m.weight === 3).length;
  if (filled <= 3) return { level: "broad", note: "Little is filled in, so many companies will look alike. Add what they do, where they are and one must-have." };
  if (essential >= 4 || form.mustHaves.length >= 7) return { level: "narrow", note: "Many essential must-haves can leave very few companies. Make one or two of them 'Matters'." };
  return { level: "spot", note: "Enough is filled in to tell companies apart. This is a guide from what you wrote; we cannot count matching companies yet." };
}
