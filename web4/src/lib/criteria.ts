/**
 * What research found for each of the brief's criteria, read from `company.research.qualification`
 * (written by the research `qualify` step). The server judges each criterion met, not met or
 * unknown, with evidence and a source; this only counts and words them. A lead with no brief has
 * no criteria, and then there is nothing to count: callers show nothing, never a zero.
 */
export type Verdict = "pass" | "fail" | "unknown";

export type Criterion = {
  id: string;
  /** `must_have`, `signal` or `disqualifier`. */
  kind: string;
  text: string;
  verdict: Verdict;
  evidence?: string;
  source?: string;
};

type Raw = { id?: string; kind?: string; criterion?: string; verdict?: string; evidence?: string; source?: string };

/** A disqualifier that is met is a fail; a must-have or signal that is met is a pass. */
function verdictOf(kind: string, verdict: string): Verdict {
  if (verdict === "unknown" || (verdict !== "met" && verdict !== "not_met")) return "unknown";
  const met = verdict === "met";
  return kind === "disqualifier" ? (met ? "fail" : "pass") : met ? "pass" : "fail";
}

export function criteriaOf(research: { [key: string]: unknown } | null | undefined): Criterion[] {
  const qualification = research?.qualification as { criteria?: Raw[] } | undefined;
  return (qualification?.criteria ?? []).map((c) => ({
    id: c.id ?? "",
    kind: c.kind ?? "must_have",
    text: c.criterion ?? "",
    verdict: verdictOf(c.kind ?? "must_have", c.verdict ?? "unknown"),
    evidence: c.evidence || undefined,
    source: c.source || undefined,
  }));
}

export type Tally = { pass: number; fail: number; unknown: number };

export const tally = (criteria: Criterion[]): Tally => ({
  pass: criteria.filter((c) => c.verdict === "pass").length,
  fail: criteria.filter((c) => c.verdict === "fail").length,
  unknown: criteria.filter((c) => c.verdict === "unknown").length,
});
