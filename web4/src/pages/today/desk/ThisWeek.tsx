import { Link } from "@tanstack/react-router";
import { OUTCOME_LABELS, type OutcomeValue } from "../../../lib/outcome";
import { Block } from "../../../ui/core";
import { useWeek } from "./api";

/** This week: only outcomes the person recorded, counted. No rates. Zero says so and points at where to record one. */
export function ThisWeek() {
  const week = useWeek();
  const counts = week.data?.counts ?? {};
  const shown = (Object.keys(OUTCOME_LABELS) as OutcomeValue[]).filter((k) => (counts[k] ?? 0) > 0);
  return (
    <section aria-labelledby="desk-week" data-testid="desk-week">
      <h2 id="desk-week" className="mb-2 text-label font-semibold tracking-wide text-muted uppercase">
        This week
      </h2>
      {week.isError && !week.data ? (
        <p className="text-body text-ink-2">I could not load this week just now.</p>
      ) : !week.data ? (
        <Block className="h-10" />
      ) : shown.length === 0 ? (
        <p className="text-body text-ink-2">
          Nothing recorded yet.{" "}
          <Link to="/leads" className="font-medium text-primary underline underline-offset-2">
            Record what came of a company
          </Link>
        </p>
      ) : (
        <>
          <p className="text-body text-ink">
            {shown.map((k, i) => (
              <span key={k}>
                {i > 0 && ", "}
                <span className="tnum font-semibold">{counts[k]}</span> {OUTCOME_LABELS[k].toLowerCase()}
              </span>
            ))}
            .
          </p>
          {week.data.recent.length > 0 && (
            <ul className="mt-1 text-small text-ink-2">
              {week.data.recent.slice(0, 3).map((r) => (
                <li key={r.company_id + r.at}>
                  <Link to="/leads/$companyId" params={{ companyId: r.company_id }} className="underline underline-offset-2">
                    {r.name}
                  </Link>
                  : {OUTCOME_LABELS[r.outcome as OutcomeValue]?.toLowerCase()}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
