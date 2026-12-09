import type { AvoidCompany } from "../lib/track";

/** A proposed employer the person answers (a relation picked, or Confirm) joins the saved list, so the answer is kept
 * with the next save; picking a relation alone does not tick it. */
export function proposalKept(values: AvoidCompany[], proposal: AvoidCompany, relation: AvoidCompany["relation"], avoid = false): AvoidCompany[] {
  if (values.some((v) => v.name === proposal.name)) return values;
  return [...values, { ...proposal, relation, avoid }];
}
