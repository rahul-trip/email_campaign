import type { Schemas } from "../../api/client";

export type Row = Schemas["LinkedInDraftRowOut"];
export type State = "drafted" | "sent" | "skipped";
export const STATES: readonly State[] = ["drafted", "sent", "skipped"];
export const NOTE_LIMIT = 200; // a free LinkedIn account's connection note
export const PAGE = 200; // the most the server gives at once; companies are kept whole within them

/** A country's short name from its ISO code ("UK", "Canada"); the browser supplies it, so nothing is invented. */
export function countryLabel(code: string): string {
  try {
    return new Intl.DisplayNames("en", { type: "region", style: "short" }).of(code) ?? code;
  } catch {
    return code;
  }
}

/** A company and everyone written to there. The company's own facts (score, hot, why) are the first row's. */
export type Group = { id: string; rows: Row[] };

/** The messages grouped by company, in the order each company first appears, so the chosen sort holds. */
export function groupByCompany(rows: readonly Row[]): Group[] {
  const groups = new Map<string, Group>();
  for (const row of rows) {
    const id = row.item.company_id;
    const group = groups.get(id);
    if (group) group.rows.push(row);
    else groups.set(id, { id, rows: [row] });
  }
  return [...groups.values()];
}

/** A company nobody could find a provable address for: LinkedIn is the way in. */
export const hasNoEmail = (row: Pick<Row, "company_status" | "failure_kind">) => row.company_status === "failed" && (row.failure_kind === "no_person" || row.failure_kind === "no_email");

/** Only a web address may be opened from a button; a profile link is data a search found. */
export const safeLink = (url?: string | null) => (url && /^https?:\/\//i.test(url) ? url : null);
