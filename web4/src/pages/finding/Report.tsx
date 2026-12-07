import { Info } from "lucide-react";
import type { Schemas } from "../../api/client";
import { describe, importRowStatus } from "../../lib/status";
import { Notice } from "../../ui/Notice";
import { InfoBadge } from "./common";

/** A short result list: one line per row, what happened to it and why, never a wall of columns. */
export function Report({ report }: { report: Schemas["IntakeOut"] }) {
  const counts = report.rows.reduce<Record<string, number>>((acc, r) => ({ ...acc, [r.status]: (acc[r.status] ?? 0) + 1 }), {});
  const shown = report.rows.slice(0, 50);
  return (
    <div className="mt-4 space-y-3" aria-live="polite">
      {report.validate_only && (
        <Notice tone="info" title="Preview only">
          Nothing has been saved yet.
        </Notice>
      )}
      <ul className="flex flex-wrap gap-2">
        {Object.entries(counts).map(([status, n]) => (
          <li key={status} className="inline-flex items-center gap-1.5">
            <InfoBadge info={describe(importRowStatus, status)} />
            <span className="tnum text-small font-semibold text-ink">{n}</span>
          </li>
        ))}
      </ul>
      <ul className="divide-y divide-line rounded-xl border border-line">
        {shown.map((r, i) => (
          <li key={r.row_id ?? i} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-small">
            <span className="tnum w-8 text-muted">{r.row_number ?? i + 1}</span>
            <InfoBadge info={describe(importRowStatus, r.status)} />
            <span className="min-w-0 flex-1 text-ink">{r.domain ?? "No website yet"}</span>
            {r.reason && <span className="basis-full text-muted sm:basis-auto">{r.reason}</span>}
          </li>
        ))}
      </ul>
      {report.rows.length > shown.length && (
        <p className="flex items-center gap-1 text-small text-muted">
          <Info className="size-4" aria-hidden /> Showing the first {shown.length} of {report.rows.length}.
        </p>
      )}
    </div>
  );
}
