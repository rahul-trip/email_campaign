/** From found to approved, and where the good ones come from. */
import type { UseQueryResult } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import type { Schemas } from "../../api/client";
import { percent } from "../../lib/format";
import { leadOutcome } from "../../lib/status";
import type { Kind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { BarRow, Loaded, Panel, TINTS } from "./parts";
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
