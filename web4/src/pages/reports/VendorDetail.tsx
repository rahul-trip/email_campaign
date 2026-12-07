import { ChevronDown } from "lucide-react";
import type { Schemas } from "../../api/client";
import { credits, percent } from "../../lib/format";
import { callOutcome, describe, serviceName } from "../../lib/status";
import { useMode } from "../../mode/ModeContext";
import { periodName } from "./period";

/** For platform staff only (the page decides who that is). Closed until asked for. */
export function VendorDetail({ cost, funnel, days }: { cost: Schemas["CostOut"]; funnel: Schemas["FunnelOut"]; days: number }) {
  const record = useMode().words.record.toLowerCase();
  const calls = Object.entries(cost.calls_by_provider).sort((a, b) => (cost.by_provider[b[0]] ?? 0) - (cost.by_provider[a[0]] ?? 0));
  return (
    <details className="card group">
      <summary className="flex min-h-14 cursor-pointer list-none flex-wrap items-center gap-3 rounded-card px-5 py-3 hover:bg-surface-2 sm:px-6">
        <h2 className="text-heading font-semibold text-ink">Vendor detail</h2>
        <span className="rounded-full bg-surface-3 px-2.5 py-0.5 text-small font-semibold text-ink-2">Staff only</span>
        <ChevronDown className="ml-auto size-5 text-muted transition-transform duration-150 group-open:rotate-180" aria-hidden />
      </summary>
      <div className="space-y-4 border-t border-line p-5 sm:p-6">
        <p className="text-small text-muted">
          {periodName(days)}. Customers pay per lead ({credits(cost.lead_charges)} in all), so a call carries no credits of its own: only older calls show any below.
          {cost.per_prospect != null && cost.total > 0 && ` Together ${credits(cost.total)}, ${credits(cost.per_prospect, false)} per ${record} across ${cost.prospects}.`}
        </p>
        <div className="relative overflow-x-auto" tabIndex={0} role="region" aria-label="Vendor calls and credits">
          <table className="w-full text-small">
            <thead>
              <tr className="text-left text-muted">
                <th className="py-1 pr-3 font-semibold">Vendor</th>
                <th className="py-1 pr-3 text-right font-semibold">Calls</th>
                <th className="py-1 pr-3 text-right font-semibold">Per-call credits</th>
                <th className="py-1 pr-3 text-right font-semibold">Share</th>
                <th className="py-1 text-right font-semibold">Failed</th>
              </tr>
            </thead>
            <tbody>
              {calls.map(([vendor, n]) => {
                const spent = cost.by_provider[vendor] ?? 0;
                const failed = funnel.vendors.find((v) => v.provider === vendor);
                return (
                  <tr key={vendor} className="border-t border-line">
                    <td className="py-1.5 pr-3 text-ink">{serviceName(vendor)}</td>
                    <td className="tnum py-1.5 pr-3 text-right text-ink-2">{n}</td>
                    <td className="tnum py-1.5 pr-3 text-right text-ink">{credits(spent, false)}</td>
                    <td className="tnum py-1.5 pr-3 text-right text-ink-2">{cost.total ? percent(spent / cost.total) : "–"}</td>
                    <td className="tnum py-1.5 text-right whitespace-nowrap text-ink-2">{failed ? `${failed.errors} of ${failed.calls}` : "–"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="text-small text-muted">
          Calls by outcome:{" "}
          {Object.entries(cost.outcomes)
            .map(([outcome, n]) => `${describe(callOutcome, outcome).label} ${n}`)
            .join(" · ") || "none"}
          . {cost.paid_calls} paid {cost.paid_calls === 1 ? "call" : "calls"}.
        </p>
      </div>
    </details>
  );
}
