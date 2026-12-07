import type { Schemas } from "../../api/client";
import { plainError, words } from "../../lib/format";
import { describe, describeHold, leadStatus } from "../../lib/status";
import type { Kind } from "../../lib/words";
import { countryName, priorityBand } from "./fields";

type Event = Schemas["TimelineOut"];
export type Tone = "good" | "attention" | "error" | "plain";
export type Line = { at: string; text: string; minor: boolean; tone: Tone; by: string | null };
const s = (v: unknown): string => (typeof v === "string" ? v : v == null ? "" : String(v));
/** ", because …" when the event kept a reason. */
const why = (d: Record<string, unknown>, key = "reason"): string => (s(d[key]) ? `: ${plainError(s(d[key]))}` : "");
const cap = (t: string) => t.replace(/^./, (c) => c.toUpperCase());

type Said = Omit<Line, "at" | "by"> | null;

/** What a company's status change means, in plain words, with the reason when one was kept. */
function moved(to: string, d: Record<string, unknown>, fit: number | null, kind: Kind, seeker: boolean): Said {
  switch (to) {
    case "researched":
      return { text: "Research finished", minor: false, tone: "plain" };
    case "qualified":
      return { text: fit != null ? `Passed the fit check (${fit}/100)` : "Passed the fit check", minor: false, tone: "good" };
    case "disqualified":
      return { text: `Stopped at the fit check${why(d)}`, minor: false, tone: "attention" };
    case "held":
      return { text: `Put on hold: ${describeHold(s(d.hold_reason), kind).label}`, minor: false, tone: "attention" };
    case "failed":
      return { text: `A step stopped${why(d, "error") || why(d)}`, minor: false, tone: "error" };
    case "new":
      return { text: s(d.reason) ? `Sent back to the start${why(d)}` : "Sent back to the start", minor: false, tone: "plain" };
    case "copy_ready":
      return { text: seeker ? "Note written" : "Draft written", minor: false, tone: "good" };
    default:
      return { text: `${describe(leadStatus, to, kind).label}${why(d)}`, minor: false, tone: "plain" };
  }
}

/** One timeline event as one plain sentence; null when it is shown elsewhere (values you set that were kept). */
function sentence(e: Event, who: string | undefined, fit: number | null, kind: Kind, seeker: boolean): Said {
  const d = e.data as Record<string, unknown>;
  const msg = seeker ? "Note" : "Email";
  switch (e.type) {
    case "created":
      if (e.entity_type === "company") return { text: `${seeker ? "Company" : "Account"} added${s(d.source) ? ` (${words(s(d.source))})` : ""}`, minor: false, tone: "plain" };
      if (e.entity_type === "contact") return { text: who ? `${who} found` : "A person was found", minor: false, tone: "plain" };
      if (e.entity_type === "message") return { text: `${msg} written`, minor: false, tone: "good" };
      return { text: "An address was recorded", minor: true, tone: "plain" };
    case "status_changed": {
      const to = s(d.to);
      if (e.entity_type === "message") {
        if (to === "rejected") return { text: `${msg} rejected${why(d)}`, minor: false, tone: "attention" };
        if (to === "bounced") return { text: `${msg} bounced`, minor: false, tone: "error" };
        return { text: `${msg} ${words(to)}`, minor: to === "generated", tone: to === "approved" || to === "sent" || to === "drafted" ? "good" : "plain" };
      }
      if (e.entity_type === "contact") return { text: `${who ?? "A person"}: ${words(to)}${why(d)}`, minor: true, tone: "plain" };
      if (e.entity_type === "contact_email") return { text: `An address was checked: ${words(to)}`, minor: true, tone: "plain" };
      return moved(to, d, fit, kind, seeker);
    }
    case "edited":
      return { text: `${msg} edited${typeof d.edit_distance === "number" ? ` (${Math.round(d.edit_distance * 100)}% changed)` : ""}`, minor: false, tone: "plain" };
    case "consent_recorded":
      return { text: `Consent recorded${who ? ` for ${who}` : ""}`, minor: false, tone: "good" };
    case "consent_withdrawn":
      return { text: "Consent withdrawn", minor: false, tone: "attention" };
    case "policy_skip_granted":
      return { text: `Country rule skipped${why(d)}`, minor: false, tone: "attention" };
    case "policy_skip_revoked":
      return { text: "Country rule applies again", minor: false, tone: "plain" };
    case "person_removed":
      return { text: "A person was removed", minor: false, tone: "plain" };
    case "deferred":
      return { text: `Waiting${why(d) || ": a step will try again"}`, minor: true, tone: "plain" };
    case "resumed":
      return { text: "Resumed after waiting for credits", minor: false, tone: "plain" };
    case "field_changed":
      return d.applied === false
        ? { text: `${fieldName(s(d.field))}: you set it, so yours was kept (the engine found ${plainValue(s(d.field), d.new) || "another value"})`, minor: false, tone: "plain" }
        : { text: `${fieldName(s(d.field))} changed`, minor: true, tone: "plain" };
    default:
      // An event this page has no words for yet is still shown, in its own words.
      return { text: `${cap(words(e.type))}${why(d)}`, minor: false, tone: "plain" };
  }
}

/** Who did it: you, a teammate, or nobody named (the engine). */
function actorName(actor: string, me: string | undefined): string | null {
  if (!actor || actor === "system") return null;
  if (actor === "operator" || (me && actor === `user:${me}`)) return "you";
  if (actor.startsWith("user:")) return "a teammate";
  return null;
}

const FIELD_NAMES: Record<string, string> = { country_code: "Country", name: "Name", priority: "Priority", campaign_id: "Campaign", legal_entity_type: "Company type", full_name: "Name", title: "Role", linkedin_url: "LinkedIn" };
export const fieldName = (field: string): string => FIELD_NAMES[field] ?? words(field).replace(/^./, (c) => c.toUpperCase());

/** A field's value in plain words: a country's name for a code, a band for a priority. */
export function plainValue(field: string, value: unknown, campaigns: Record<string, string> = {}): string {
  if (value == null || value === "") return "";
  if (field === "country_code") return countryName(String(value));
  if (field === "priority") return priorityBand(Number(value));
  if (field === "campaign_id") return campaigns[String(value)] ?? "another campaign";
  if (typeof value === "object") return "";
  return String(value);
}

export type Kept = { field: string; label: string; yours: string; found: string; at: string };

/**
 * The values you set that the engine tried to change (timeline `field_changed` with
 * `applied: false`): yours was kept, theirs is shown. Only the latest per field.
 */
export function keptValues(events: Event[], current: Record<string, unknown>, campaigns: Record<string, string> = {}): Kept[] {
  const out = new Map<string, Kept>();
  for (const e of events) {
    const d = e.data as Record<string, unknown>;
    if (e.type !== "field_changed" || d.applied !== false || e.entity_type !== "company") continue;
    const field = s(d.field);
    const found = plainValue(field, d.new, campaigns);
    if (!found) continue;
    const prev = out.get(field);
    if (prev && prev.at > e.at) continue;
    out.set(field, { field, label: fieldName(field), yours: plainValue(field, field in current ? current[field] : d.old, campaigns) || "Not set", found, at: e.at });
  }
  return [...out.values()];
}

/** Newest first. Repeats in a row collapse; minor lines show only when asked. `me` is the signed-in user's id. */
export function activityLines(events: Event[], names: Record<string, string>, fit: number | null, kind: Kind, detailed: boolean, me?: string): (Line & { count: number })[] {
  const out: (Line & { count: number })[] = [];
  for (const e of [...events].reverse()) {
    const line = sentence(e, names[e.entity_id], fit, kind, kind === "job_seeker");
    if (!line || (line.minor && !detailed)) continue;
    const by = actorName(e.actor, me);
    const last = out.at(-1);
    if (last && last.text === line.text && last.by === by) last.count += 1;
    else out.push({ ...line, at: e.at, by, count: 1 });
  }
  return out;
}
