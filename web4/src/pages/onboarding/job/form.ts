/**
 * What a job seeker tells setup, kept as one form across steps 1 to 3 (the profile) and the roles
 * (step 2). The search is saved the way web3 saves it, as readable text plus the brief written from
 * it, so the lead pages, Searches and the engine all read the same thing.
 */
import { client, ok } from "../../../api/client";
import { avoidOf, termsOf, type AvoidCompany, type PrivateTerm } from "../../../lib/track";
import { TRACK_WORDS } from "../../../lib/words";
import { mergeBrief, readBrief, str, strs, type Brief, type Campaign, type Must, type Profile } from "../api";

export type Seeker = {
  name: string;
  title: string;
  years: string;
  location: string;
  overlap: string;
  /** The person's own IANA timezone, shown and filled in only. */
  timezone?: string;
  notice: string;
  skills: string[];
  proof: string[];
  roles: string[];
  narrative: string;
  /** Corporate seekers only; absent in a draft kept before these existed. */
  avoid?: AvoidCompany[];
  terms?: PrivateTerm[];
  /** What each box was filled from, so "From your résumé. Check it." can say so. */
  drafted: string[];
};

export const seekerOf = (p: Profile): Seeker => ({
  name: str(p.signature_name),
  title: str(p.signature_title),
  years: p.years == null ? "" : String(p.years),
  location: str(p.location),
  overlap: str(p.overlap_hours),
  timezone: str(p.timezone),
  notice: str(p.notice_period),
  skills: strs(p.technologies),
  proof: strs(p.case_studies),
  roles: strs(p.roles_sought),
  narrative: str(p.narrative),
  avoid: avoidOf(p.avoid_companies),
  terms: termsOf(p.private_terms),
  drafted: [],
});

/** The two private lists as the profile takes them; nothing when there are none and never were. */
export const listsOf = (s: Seeker) => ({
  ...((s.avoid?.length || s.drafted.includes("avoid")) && { avoid_companies: s.avoid ?? [] }),
  ...((s.terms?.length || s.drafted.includes("terms")) && { private_terms: s.terms ?? [] }),
});

/** A draft fills only what is blank; what the person typed stays. */
export function fillFrom(old: Seeker, fields: Record<string, unknown>): Partial<Seeker> {
  const patch: Partial<Seeker> = {};
  const drafted: string[] = [];
  const text = (k: "name" | "title" | "location" | "overlap" | "notice" | "narrative", key: string) => {
    if (!old[k].trim() && str(fields[key]).trim()) ((patch[k] = str(fields[key])), drafted.push(k));
  };
  text("name", "signature_name");
  text("title", "signature_title");
  text("location", "location");
  text("overlap", "overlap_hours");
  text("notice", "notice_period");
  if (!str(old.timezone).trim() && str(fields.timezone).trim()) ((patch.timezone = str(fields.timezone)), drafted.push("timezone"));
  text("narrative", "narrative");
  if (!old.years.trim() && fields.years != null && String(fields.years).trim()) ((patch.years = String(fields.years)), drafted.push("years"));
  const list = (k: "skills" | "proof" | "roles", key: string) => {
    if (!old[k].length && strs(fields[key]).length) ((patch[k] = strs(fields[key])), drafted.push(k));
  };
  list("skills", "technologies");
  list("proof", "case_studies");
  list("roles", "roles_sought");
  // Once filled they are the person's: an emptied list is not filled again.
  if (!old.avoid?.length && !old.drafted.includes("avoid") && avoidOf(fields.avoid_companies).length) ((patch.avoid = avoidOf(fields.avoid_companies)), drafted.push("avoid"));
  if (!old.terms?.length && !old.drafted.includes("terms") && termsOf(fields.private_terms).length) ((patch.terms = termsOf(fields.private_terms)), drafted.push("terms"));
  return { ...patch, drafted: [...new Set([...old.drafted, ...drafted])] };
}

// ------------------------------------------------------------------ what the person wants

export type Want = {
  roles: string[];
  titles: string[];
  arrangement: "remote" | "hybrid" | "onsite";
  places: string[];
  stages: string[];
  sizes: string[];
  salary: string;
  must: string[];
  signs: string[];
  breakers: string[];
};
export const emptyWant = (roles: string[], titles: string[] = TRACK_WORDS.engineering.writeTo): Want => ({ roles, titles, arrangement: "remote", places: [], stages: [], sizes: [], salary: "", must: [], signs: [], breakers: [] });

/** The brief this want describes, as far as it goes (the meter and the saved brief both use it). */
export const briefOf = (w: Want): Brief => ({
  summary: "",
  segments: [],
  regions: w.places.filter((p) => p !== "Remote"),
  size_range: "",
  funding_stages: w.stages,
  must_haves: w.must.map((text): Must => ({ text, weight: 2 })),
  buying_signals: w.signs,
  disqualifiers: w.breakers,
  size_classes: w.sizes,
  remote: w.arrangement === "remote",
});

const oneLine = (t: string) => t.replace(/\s*\n\s*/g, "; ").trim();
/** The readable text the search keeps (`icp_description`): one labelled line per answer. */
export function compose(w: Want, skills: string[]): string {
  const lines: [string, string][] = [
    ["Roles I want", w.roles.join(", ")],
    ["My stack", skills.join(", ")],
    ["Kind of company", w.must.join("; ")],
    ["Company stage", w.stages.join(", ")],
    ["Where", [...(w.arrangement === "remote" ? ["Remote"] : []), ...w.places.filter((p) => p !== "Remote")].join(", ")],
    ["Avoid", w.breakers.join("; ")],
  ];
  const extra = [w.arrangement !== "remote" ? `Work arrangement: ${w.arrangement === "hybrid" ? "hybrid" : "on site"}.` : "", w.salary.trim() ? `Salary floor: ${oneLine(w.salary)} (a note for me; it is not scored).` : ""];
  return ["Companies that could hire me.", ...lines.filter(([, v]) => v).map(([k, v]) => `${k}: ${oneLine(v)}.`), ...extra].filter(Boolean).join("\n");
}

/** Write the brief from the search's text, then put the person's own structured answers over it. */
export async function writeBrief(campaign: Campaign, w: Want): Promise<void> {
  const path = { params: { path: { campaign_id: campaign.id } } };
  const written = await ok(client.POST("/api/settings/campaigns/{campaign_id}/brief/regenerate", path));
  const drafted = readBrief(written.icp_brief);
  const mine = briefOf(w);
  const joined = <T,>(a: T[], b: T[]) => (b.length ? b : a);
  const next: Brief = {
    ...drafted,
    regions: joined(drafted.regions, mine.regions),
    funding_stages: joined(drafted.funding_stages, mine.funding_stages),
    must_haves: joined(drafted.must_haves, mine.must_haves),
    buying_signals: joined(drafted.buying_signals, mine.buying_signals),
    disqualifiers: joined([] as string[], mine.disqualifiers),
    size_classes: mine.size_classes,
    remote: mine.remote,
  };
  await ok(client.PATCH("/api/settings/campaigns/{campaign_id}", { ...path, body: { icp_brief: mergeBrief(written.icp_brief, next) } }));
}
