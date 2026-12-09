/** Needs you's search, filters and sort, over the held, failed and credit cards already read. */
import { Flame, X } from "lucide-react";
import { countryName } from "../records/fields";
import { SOURCES } from "../records/query";
import type { Row } from "../records/data";
import { describeHold } from "../../lib/status";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { Button } from "../../ui/core";
import { ChipToggle, Input, Select } from "../../ui/form";

export type Narrow = {
  q: string;
  hot: boolean;
  fit: number;
  step: string;
  source: string;
  country: string;
  reason: string;
  sort: Sort;
};
type Sort = "fit" | "oldest" | "newest" | "name";
export const OPEN: Narrow = {
  q: "",
  hot: false,
  fit: 0,
  step: "",
  source: "",
  country: "",
  reason: "",
  sort: "fit",
};

const STEPS = ["research", "gate", "contacts", "email", "copy", "deliver"] as const;
const time = (iso: string | null | undefined) => (iso ? new Date(iso).getTime() : 0);
const SORTS: Record<Sort, (a: Row, b: Row) => number> = {
  fit: (a, b) => (b.fit_score ?? -1) - (a.fit_score ?? -1),
  oldest: (a, b) => time(a.updated_at) - time(b.updated_at),
  newest: (a, b) => time(b.created_at) - time(a.created_at),
  name: (a, b) => (a.name ?? a.domain).localeCompare(b.name ?? b.domain),
};

export const narrowed = (n: Narrow) => n.q.trim() !== "" || n.hot || n.fit > 0 || n.step !== "" || n.source !== "" || n.country !== "" || n.reason !== "";

/** The rows that pass, in the chosen order. */
export function apply(rows: Row[], n: Narrow): Row[] {
  const q = n.q.trim().toLowerCase();
  return rows
    .filter(
      (c) =>
        (!q || [c.name, c.domain, c.summary?.contact_name].some((v) => v?.toLowerCase().includes(q))) &&
        (!n.hot || c.hot) &&
        (c.fit_score ?? 0) >= n.fit &&
        (!n.step || c.failed_stage === n.step || c.credit_wait_step === n.step) &&
        (!n.source || c.source === n.source) &&
        (!n.country || c.country_code === n.country) &&
        (!n.reason || c.hold_reason === n.reason),
    )
    .sort(SORTS[n.sort]);
}

export function NeedsFilter({ value, onChange, rows, shown, total }: { value: Narrow; onChange: (n: Narrow) => void; rows: Row[]; shown: number; total: number }) {
  const { mode, words } = useMode();
  const job = mode === "job";
  const kind = useKind();
  const set = (part: Partial<Narrow>) => onChange({ ...value, ...part });
  const countries = [...new Set(rows.map((c) => c.country_code).filter((c): c is string => !!c))].sort();
  const reasons = [...new Set(rows.map((c) => c.hold_reason).filter((r): r is NonNullable<typeof r> => !!r))].sort();
  const stepWord: Record<(typeof STEPS)[number], string> = {
    research: "Research",
    gate: job ? "The fit check" : "Qualification",
    contacts: "People",
    email: job ? "The work address" : "The email address",
    copy: job ? "Writing the note" : "Writing the email",
    deliver: "The mailbox",
  };
  return (
    <div className="mb-4 rounded-card border border-line bg-surface p-3 sm:p-4" role="search" aria-label={`Filter ${words.records.toLowerCase()}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          type="search"
          value={value.q}
          onChange={(e) => set({ q: e.target.value })}
          placeholder={`Search ${words.record.toLowerCase()}, website or person`}
          aria-label="Search"
          className="min-w-0 flex-1 basis-56"
        />
        <ChipToggle picked={value.hot} onToggle={() => set({ hot: !value.hot })}>
          <Flame className="size-3.5" aria-hidden /> {job ? "Best matches only" : "Hot only"}
        </ChipToggle>
        <Select aria-label="Minimum fit" value={value.fit} onChange={(e) => set({ fit: Number(e.target.value) })} className="!w-auto max-w-full">
          <option value={0}>Any fit</option>
          {[40, 60, 70, 80, 90].map((n) => (
            <option key={n} value={n}>
              Fit {n}+
            </option>
          ))}
        </Select>
        <Select aria-label="Step that stopped" value={value.step} onChange={(e) => set({ step: e.target.value })} className="!w-auto max-w-full">
          <option value="">Any step</option>
          {STEPS.map((s) => (
            <option key={s} value={s}>
              {stepWord[s]}
            </option>
          ))}
        </Select>
        <Select aria-label="Source" value={value.source} onChange={(e) => set({ source: e.target.value })} className="!w-auto max-w-full">
          <option value="">Any source</option>
          {Object.entries(SOURCES).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </Select>
        {countries.length > 1 && (
          <Select aria-label="Country" value={value.country} onChange={(e) => set({ country: e.target.value })} className="!w-auto max-w-full">
            <option value="">Any country</option>
            {countries.map((c) => (
              <option key={c} value={c}>
                {countryName(c)}
              </option>
            ))}
          </Select>
        )}
        {reasons.length > 1 && (
          <Select aria-label="Hold reason" value={value.reason} onChange={(e) => set({ reason: e.target.value })} className="!w-auto max-w-full">
            <option value="">Any reason</option>
            {reasons.map((r) => (
              <option key={r} value={r}>
                {describeHold(r, kind).label}
              </option>
            ))}
          </Select>
        )}
        <Select aria-label="Sort" value={value.sort} onChange={(e) => set({ sort: e.target.value as Sort })} className="!w-auto max-w-full">
          <option value="fit">Sort: Best fit</option>
          <option value="oldest">Sort: Waiting longest</option>
          <option value="newest">Sort: Newest</option>
          <option value="name">Sort: A to Z</option>
        </Select>
        {narrowed(value) && (
          <Button variant="tertiary" size="sm" onClick={() => onChange({ ...OPEN, sort: value.sort })}>
            <X className="size-3.5" aria-hidden /> Clear
          </Button>
        )}
      </div>
      {narrowed(value) && (
        <p className="mt-2 text-small text-muted" role="status">
          Showing {shown} of {total}.
        </p>
      )}
    </div>
  );
}
