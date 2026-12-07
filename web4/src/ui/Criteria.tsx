import type { Criterion } from "../lib/criteria";
import { StatusBadge } from "./badges";

const KIND: Record<string, string> = { must_have: "Must-have", signal: "Good sign", disqualifier: "Rule-out" };

/**
 * A score is never shown alone: each criterion is a Pass, Fail or Unknown with the evidence found
 * and where it came from. Unknown stays visible (the record is still actionable), never hidden.
 */
export function CriteriaList({ criteria }: { criteria: Criterion[] }) {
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
                {c.source && (
                  <>
                    {" "}
                    <a href={c.source} target="_blank" rel="noreferrer" className="font-semibold text-primary hover:underline">
                      source
                    </a>
                  </>
                )}
              </p>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
