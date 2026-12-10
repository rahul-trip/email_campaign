import type { Criterion } from "../lib/criteria";
import { evidenceLink, fromTheirSite } from "../lib/evidence";
import { StatusBadge } from "./badges";

const KIND: Record<string, string> = { must_have: "Must-have", signal: "Good sign", disqualifier: "Rule-out" };

/**
 * A score is never shown alone: each criterion is a Pass, Fail or Unknown with the evidence found
 * and where it came from. Unknown stays visible (the record is still actionable), never hidden.
 */
export function CriteriaList({ criteria, domain = "" }: { criteria: Criterion[]; domain?: string }) {
  if (!criteria.length) return <p className="text-small text-muted">No brief to judge this against yet.</p>;
  return (
    <ul className="divide-y divide-line">
      {criteria.map((c) => (
        <li key={c.id || c.text} className="flex items-start gap-3 py-2.5">
          <StatusBadge kind={c.verdict} className="mt-0.5" />
          <div className="min-w-0 flex-1">
            <div className="text-body text-ink">
              {c.text} <span className="text-label font-semibold text-muted">{KIND[c.kind] ?? c.kind}</span>
            </div>
            {c.evidence && (
              <p className="text-small text-muted">
                &ldquo;{c.evidence}&rdquo;
                {evidenceLink(c.source, domain) && (
                  <>
                    {" "}
                    <a href={evidenceLink(c.source, domain)?.href} target="_blank" rel="noreferrer" className="font-semibold text-primary hover:underline">
                      source
                    </a>
                  </>
                )}
                {!evidenceLink(c.source, domain) && fromTheirSite(c.source, domain, c.fromSite) && " · their website"}
              </p>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
