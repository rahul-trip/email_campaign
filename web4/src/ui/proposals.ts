import type { AvoidCompany } from "../lib/track";

/** A proposed employer the person answers (a relation picked, or Confirm) joins the saved list, so the answer is kept
 * with the next save; picking a relation alone does not tick it. */
export function proposalKept(values: AvoidCompany[], proposal: AvoidCompany, relation: AvoidCompany["relation"], avoid = false): AvoidCompany[] {
  if (values.some((v) => v.name === proposal.name)) return values;
  return [...values, { ...proposal, relation, avoid }];
}

/** The saved rows that share a company name (one group per name, in first-seen order), as indexes into the list. */
export function avoidGroups(values: AvoidCompany[]): { name: string; idx: number[] }[] {
  const groups = new Map<string, { name: string; idx: number[] }>();
  values.forEach((v, i) => {
    const key = v.name.normalize("NFKC").trim().toLowerCase();
    const g = groups.get(key);
    if (g) g.idx.push(i);
    else groups.set(key, { name: v.name, idx: [i] });
  });
  return [...groups.values()];
}

/** Apply a change to every row of a group; each row keeps its own domain and flag otherwise. */
export function setGroup(values: AvoidCompany[], idx: number[], change: Partial<AvoidCompany>): AvoidCompany[] {
  return values.map((x, j) => (idx.includes(j) ? { ...x, ...change } : x));
}

/** The group's relation, or null when its rows disagree. */
export const groupRelation = (values: AvoidCompany[], idx: number[]): AvoidCompany["relation"] | null => {
  const first = values[idx[0]!]!.relation;
  return idx.every((i) => values[i]!.relation === first) ? first : null;
};

export const sitesText = (n: number) => `${n} ${n === 1 ? "site" : "sites"}`;
