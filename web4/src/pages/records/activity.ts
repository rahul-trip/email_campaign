import type { Schemas } from "../../api/client";
import { words } from "../../lib/format";
import { describe, describeHold, leadStatus } from "../../lib/status";
import type { Kind } from "../../lib/words";
import { countryName, priorityBand } from "./fields";

type Event = Schemas["TimelineOut"];
export type Line = { at: string; text: string; minor: boolean };
const s = (v: unknown): string => (typeof v === "string" ? v : v == null ? "" : String(v));

/** One timeline event as one plain sentence; null when it is engineering noise. */
function sentence(e: Event, who: string | undefined, fit: number | null, kind: Kind, seeker: boolean): Omit<Line, "at"> | null {
  const d = e.data as Record<string, unknown>;
  const msg = seeker ? "Note" : "Email";
  switch (e.type) {
    case "created":
      if (e.entity_type === "company") return { text: `${seeker ? "Company" : "Account"} added${s(d.source) ? ` (${words(s(d.source))})` : ""}`, minor: false };
      if (e.entity_type === "contact") return { text: who ? `${who} found` : "A person was found", minor: false };
      if (e.entity_type === "message") return { text: `${msg} written`, minor: false };
      return { text: "An address was recorded", minor: true };
    case "status_changed": {
      const to = s(d.to);
      if (e.entity_type === "message") return { text: `${msg} ${words(to)}`, minor: to === "generated" };
      if (e.entity_type === "contact") return { text: `${who ?? "A person"}: ${words(to)}`, minor: true };
      if (e.entity_type === "contact_email") return { text: "An address was checked", minor: true };
      if (to === "qualified") return { text: fit != null ? `Passed the fit check (${fit}/100)` : "Passed the fit check", minor: false };
      if (to === "held") return { text: `Put on hold: ${describeHold(s(d.hold_reason), kind).label}`, minor: false };
      if (to === "failed") return { text: "A step stopped", minor: false };
      return { text: describe(leadStatus, to, kind).label, minor: false };
    }
    case "edited":
      return { text: `${msg} edited`, minor: false };
    case "consent_recorded":
      return { text: `Consent recorded${who ? ` for ${who}` : ""}`, minor: false };
    case "person_removed":
      return { text: "A person was removed", minor: false };
    case "resumed":
      return { text: "Resumed after waiting for credits", minor: false };
    case "field_changed":
      return d.applied === false
        ? { text: `${fieldName(s(d.field))}: you set it, so yours was kept (the engine found ${plainValue(s(d.field), d.new) || "another value"})`, minor: false }
        : { text: `${fieldName(s(d.field))} changed`, minor: true };
    default:
      return { text: words(e.type), minor: true };
  }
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

/** Newest first. Repeats in a row collapse; minor lines show only when asked. */
export function activityLines(events: Event[], names: Record<string, string>, fit: number | null, kind: Kind, detailed: boolean): (Line & { count: number })[] {
  const out: (Line & { count: number })[] = [];
  for (const e of [...events].reverse()) {
    const line = sentence(e, names[e.entity_id], fit, kind, kind === "job_seeker");
    if (!line || (line.minor && !detailed)) continue;
    const last = out.at(-1);
    if (last && last.text === line.text) last.count += 1;
    else out.push({ ...line, at: e.at, count: 1 });
  }
  return out;
}
