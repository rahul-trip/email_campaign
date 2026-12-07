/** From found to approved, and where the good ones come from. */
import type { UseQueryResult } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import type { Schemas } from "../../api/client";
import { percent } from "../../lib/format";
import { discoverySource, leadOutcome, serviceName } from "../../lib/status";
import type { Kind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { Bar, BarRow, Loaded, Panel, TINTS } from "./parts";
import { periodName } from "./period";

/** Statuses that show a first draft was written, and that it was approved. */
const DRAFTED = ["copy_ready", "approved", "rejected", "in_sequence", "replied", "completed"];
const APPROVED = ["approved", "in_sequence", "replied", "completed"];

export function FunnelPanel({ query, days, kind }: { query: UseQueryResult<Schemas["FunnelOut"]>; days: number; kind?: Kind }) {
  const { words } = useMode();
  const records = words.records.toLowerCase();
  return (
    <Panel title="From found to approved" aside={periodName(days)}>
      <Loaded query={query} tall>
        {(d) => {
          if (d.named === 0 && d.leads === 0) return <p className="text-body text-muted">Nothing in this period yet. This fills in once a search has run.</p>;
          const now = (statuses: string[]) => statuses.reduce((sum, s) => sum + (d.outcomes[s] ?? 0), 0);
          const fromSearches = d.became_leads ?? 0;
          const top = Math.max(1, d.named, d.leads);
          const steps = [
            {
              label: "Found by searches",
              n: d.named,
              note: d.named > 0 ? `${d.judged} read and judged (${percent(d.judged / d.named)}) · ${fromSearches} added (${percent(fromSearches / d.named)})` : undefined,
            },
            { label: "Added", n: d.leads, note: d.leads !== fromSearches ? `All routes: ${fromSearches} from these searches` : undefined },
            { label: "Drafted", n: now(DRAFTED), note: undefined },
            { label: "Approved", n: now(APPROVED), note: undefined },
          ];
          const outcomes = Object.entries(d.outcomes).sort((a, b) => b[1] - a[1]);
          return (
            <>
              <ul className="space-y-3">
                {steps.map((s, i) => (
                  <BarRow key={s.label} label={s.label} value={s.n} share={s.n / top} note={s.note} tint={TINTS[Math.min(i, 2)]} />
                ))}
              </ul>
              <p className="mt-4 text-small text-muted">
                Drafted and Approved count the added {records} by where they are now, so one held or stopped after its draft is left out.
              </p>
              {outcomes.length > 0 && (
                <details className="group mt-3">
                  <summary className="flex min-h-8 cursor-pointer list-none items-center gap-1 rounded-lg text-small font-semibold text-ink-2 hover:text-ink pointer-coarse:min-h-11">
                    <ChevronRight className="size-4 transition-transform duration-150 group-open:rotate-90" aria-hidden />
                    Where the added {records} are now
                  </summary>
                  <ul className="mt-3 space-y-3">
                    {outcomes.map(([key, n]) => (
                      <BarRow key={key} label={leadOutcome(key, kind)} value={n} share={d.leads ? n / d.leads : 0} note={d.leads ? percent(n / d.leads) : undefined} tint={TINTS[1]} />
                    ))}
                  </ul>
                </details>
              )}
            </>
          );
        }}
      </Loaded>
    </Panel>
  );
}

export function SourcesPanel({ query }: { query: UseQueryResult<Schemas["SourceYieldOut"][]> }) {
  const { words } = useMode();
  const records = words.records.toLowerCase();
  const window = query.data?.[0]?.days ?? 90;
  return (
    <Panel title={`Where good ${records} come from`} aside={`Last ${window} days, whatever the period`}>
      <Loaded query={query} tall>
        {(rows) =>
          rows.length === 0 ? (
            <p className="text-body text-muted">Nothing yet. This fills in once a search has run.</p>
          ) : (
            <>
              <p className="mb-3 text-small text-muted">Share of what each source found that passed the fit check.</p>
              <ul className="space-y-4">
                {rows.map((row, i) => (
                  <li key={row.source}>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span className="min-w-0 flex-1 text-body text-ink-2 sm:w-44 sm:flex-none">{discoverySource[row.source] ?? serviceName(row.source)}</span>
                      <div className="order-last w-full sm:order-none sm:w-auto sm:min-w-16 sm:flex-1">
                        <Bar share={row.rate} tint={TINTS[Math.min(i, TINTS.length - 1)]} />
                      </div>
                      <span className="tnum w-12 text-right text-body font-semibold text-ink">{percent(row.rate)}</span>
                    </div>
                    <div className="tnum mt-1 text-small text-muted">
                      {row.found} found · {row.qualified} passed · {row.leads} added
                    </div>
                  </li>
                ))}
              </ul>
              <p className="mt-4 text-small text-muted">Held or stopped ones do not count as passed. Searches ask the best sources first, and for more.</p>
            </>
          )
        }
      </Loaded>
    </Panel>
  );
}
