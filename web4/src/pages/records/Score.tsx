import { evidenceLink, fromTheirSite } from "../../lib/evidence";
import { useState } from "react";
import { a } from "../../mode/dictionary";
import { client, ok } from "../../api/client";
import { criteriaOf, type Criterion } from "../../lib/criteria";
import { ago } from "../../lib/format";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { FitRing } from "../../ui/FitRing";
import { Button, Card } from "../../ui/core";
import { ExternalLink, Plus } from "lucide-react";
import { ConfirmDialog } from "../../ui/overlay";
import { useAct } from "./act";
import { RuleOutDialog, useRuleOutWords } from "./ruleOut";
import type { Company } from "./data";

/** The score with each criterion's Pass / Fail / Unknown, and for a screened-out record a way to override. */
export function ScoreCard({ company, minimum, readOnly, canRuleOut, judgedAt }: { company: Company; minimum: number | null; readOnly: boolean; canRuleOut: boolean; judgedAt?: string | null }) {
  const { words } = useMode();
  const { run, is } = useAct();
  const [asking, setAsking] = useState(false);
  const [ruling, setRuling] = useState(false);
  const { many } = useRuleOutWords();
  const criteria = criteriaOf(company.research);
  const screenedOut = company.bucket === "screened_out" || company.status === "disqualified";
  const score = company.fit_score;
  const blocked = blockedByRule(company);
  const parts = partsOf(company.research, score);
  const recheck = recheckLine(company.research);
  const override = async () => {
    const done = await run("requalify", () => ok(client.POST("/api/companies/{company_id}/requalify", { params: { path: { company_id: company.id } } })), {
      done: `Qualified by you. It goes on to find people and write.`,
    });
    if (done) setAsking(false);
  };
  return (
    <Card as="section" aria-labelledby="score" className="p-5">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-line pb-3">
        <FitRing score={score} minimum={minimum} size="lg" focusable />
        <h2 id="score" className="text-title font-semibold text-ink">
          {words.score} <span className="tnum text-primary-on-soft">{score ?? "—"}</span>
        </h2>
        {(parts || judgedAt || recheck) && (
          <span className="tnum text-small text-ink-2">
            {parts}
            {parts && judgedAt && " · "}
            {judgedAt && `Checked ${ago(judgedAt)}`}
            {recheck && `${judgedAt || parts ? " · " : ""}${recheck}`}
          </span>
        )}
      </div>
      {criteria.length > 0 ? (
        <>
          <Evidence criteria={criteria} domain={company.domain} weights={weightsOf(company.research)} />
          {company.fit_reason && !screenedOut && <p className="mt-3 max-w-[70ch] text-body text-ink-2">{company.fit_reason}</p>}
        </>
      ) : (
        <p className="py-2 text-body text-ink-2">{company.fit_reason ?? "Not scored yet."}</p>
      )}
      {screenedOut && (
        <div className="mt-3 border-t border-line pt-4">
          <h3 className="mb-2 text-label font-semibold tracking-wide text-muted uppercase">Screened out</h3>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-surface-2 px-4 py-3">
            <p className="text-small text-ink-2">
              {score != null ? <span className="tnum">Score {score}</span> : "Not scored"}
              {blocked ? " · blocked by this country's rule" : minimum != null && (
                <>
                  {" · below your minimum of "}
                  <span className="tnum">{minimum}</span>
                </>
              )}
              {" · stopped after research"}
            </p>
            {!readOnly && !blocked && (
              <Button size="sm" variant="secondary" onClick={() => setAsking(true)}>
                Override and qualify
              </Button>
            )}
          </div>
          {company.fit_reason && criteria.length > 0 && <p className="mt-3 max-w-[70ch] text-body text-ink-2">{company.fit_reason}</p>}
        </div>
      )}
      {canRuleOut && (
        <div className="mt-3 border-t border-line pt-3">
          <Button variant="tertiary" size="sm" className="-ml-3" onClick={() => setRuling(true)}>
            <Plus className="size-4" aria-hidden /> Not a fit → add to {many}
          </Button>
        </div>
      )}
      <RuleOutDialog companyId={company.id} name={company.name ?? company.domain} open={ruling} onClose={() => setRuling(false)} />
      <ConfirmDialog open={asking} title="Qualify it anyway?" confirmLabel="Override and qualify" busy={is("requalify")} onCancel={() => setAsking(false)} onConfirm={() => void override()}>
        Your choice wins over the score. It goes on to find people and an address, which uses AI credits, and {a(words.message.toLowerCase())} is written for you to review.
      </ConfirmDialog>
    </Card>
  );
}

/** Stopped because its country's rule forbids contact, which is not a low score. */
export const blockedByRule = (company: Company): boolean =>
  company.status === "disqualified" && (company.policy_decision as { outcome?: string } | null)?.outcome === "block";

const KIND: Record<string, string> = { must_have: "Must-have", signal: "Good sign", disqualifier: "Rule-out" };

/**
 * Each criterion: its Pass / Fail / Unknown, the evidence research quoted, where it came from and
 * how old the check is. Every criterion is judged in the same research pass, so the age is that
 * pass's time; the server keeps no time per criterion.
 */
function Evidence({ criteria, domain, weights }: { criteria: Criterion[]; domain: string; weights: (number | undefined)[] }) {
  return (
    <ul className="divide-y divide-line">
      {criteria.map((c, i) => {
        const weight = c.kind === "must_have" ? weights[i] : undefined;
        const link = evidenceLink(c.source, domain);
        const site = !link && !!c.evidence && fromTheirSite(c.source, domain, c.fromSite);
        return (
          <li key={c.id || c.text} className="flex items-start justify-between gap-3 py-4">
            <div className="min-w-0 flex-1">
              <div className="text-body leading-snug font-semibold break-words text-ink first-letter:uppercase">{c.text}</div>
              <div className="mt-0.5 text-small text-muted">
                {KIND[c.kind] ?? c.kind}
                {weight != null && weight !== 1 && <span className="tnum"> · counts ×{weight}</span>}
              </div>
              <p className="mt-1.5 max-w-[70ch] text-body leading-relaxed break-words text-ink-2">
                {c.evidence ? <>&lsquo;{c.evidence}&rsquo;</> : <span className="text-muted">No evidence found</span>}
                {link && (
                  <>
                    <br />
                    <a href={link.href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 font-semibold text-primary hover:underline">
                      {link.label}
                      <ExternalLink className="size-3" aria-hidden />
                      <span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  </>
                )}
                {site && <span className="text-muted"> · their website</span>}
              </p>
            </div>
            <StatusBadge kind={c.verdict} />
          </li>
        );
      })}
    </ul>
  );
}

type Recheck = { pages?: string[]; score_before?: number };

/** "Fact-checked against 5 more pages · was 78", when a strong lead's score was worked out again. */
const recheckLine = (research: Company["research"]): string => {
  const r = (research?.qualification as { recheck?: Recheck } | undefined)?.recheck;
  if (!r) return "";
  const n = r.pages?.length ?? 0;
  const was = typeof r.score_before === "number" ? ` · was ${r.score_before}` : "";
  return `Fact-checked against ${n} more page${n === 1 ? "" : "s"}${was}`;
};

type RawCriterion = { kind?: string; weight?: number; verdict?: string };

/** Each criterion's weight, in the order `criteriaOf` reads them. */
const weightsOf = (research: Company["research"]): (number | undefined)[] =>
  ((research?.qualification as { criteria?: RawCriterion[] } | undefined)?.criteria ?? []).map((c) => (typeof c.weight === "number" ? c.weight : undefined));

/**
 * "Must-haves 56/80 · Signals 10/20", worked out as the server scores (outbound/domain/qualification.py:
 * must-haves up to 80 by weight, an unknown one counting half, 60 with none; 10 a met signal, up to 20).
 * Shown only when the parts add up to the score: a ruled-out, overridden or older score shows none.
 */
function partsOf(research: Company["research"], score: number | null): string | null {
  const q = research?.qualification as { criteria?: RawCriterion[]; ruled_out?: boolean } | undefined;
  const list = q?.criteria;
  if (!list?.length || q?.ruled_out || score == null) return null;
  const musts = list.filter((c) => c.kind === "must_have");
  const weight = (c: RawCriterion) => (typeof c.weight === "number" ? c.weight : 0);
  const total = musts.reduce((n, c) => n + weight(c), 0);
  if (musts.length && !total) return null;
  const met = musts.filter((c) => c.verdict === "met").reduce((n, c) => n + weight(c), 0);
  const unknown = musts.filter((c) => c.verdict === "unknown").reduce((n, c) => n + weight(c), 0);
  const must = total ? Math.floor((80 * (met + unknown / 2)) / total + 0.5) : 60;
  const signals = Math.min(20, 10 * list.filter((c) => c.kind === "signal" && c.verdict === "met").length);
  if (Math.min(100, must + signals) !== score) return null;
  return `${total ? "Must-haves" : "No must-haves"} ${must}/80 · Signals ${signals}/20`;
}
