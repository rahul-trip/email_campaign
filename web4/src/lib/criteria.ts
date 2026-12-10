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
  fromSite?: boolean;
};

type Raw = { id?: string; kind?: string; criterion?: string; verdict?: string; evidence?: string; source?: string; from_site?: boolean };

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
    fromSite: c.from_site === true,
  }));
}

export type Tally = { pass: number; fail: number; unknown: number };

/**
 * The tally in words, must-haves and signals named apart, so it agrees with the fit reason's
 * "Meets 3 of 4 must-haves" (outbound/domain/qualification.py). Empty when nothing was judged.
 */
export function tallyWords(criteria: Criterion[]): string {
  const of = (kind: string) => criteria.filter((c) => c.kind === kind);
  const met = (list: Criterion[]) => list.filter((c) => c.verdict === "pass").length;
  const musts = of("must_have");
  const signals = of("signal");
  const ruledOut = of("disqualifier").filter((c) => c.verdict === "fail").length;
  const unknown = criteria.filter((c) => c.verdict === "unknown").length;
  const parts: string[] = [];
  if (musts.length) parts.push(`Must-haves ${met(musts)} of ${musts.length} met`);
  if (signals.length) parts.push(`Signals ${met(signals)} of ${signals.length}`);
  if (ruledOut) parts.push(`${ruledOut} rule-out${ruledOut === 1 ? "" : "s"} met`);
  if (unknown) parts.push(`${unknown} not known yet`);
  return parts.join(" · ");
}

export const tally = (criteria: Criterion[]): Tally => ({
  pass: criteria.filter((c) => c.verdict === "pass").length,
  fail: criteria.filter((c) => c.verdict === "fail").length,
  unknown: criteria.filter((c) => c.verdict === "unknown").length,
});
