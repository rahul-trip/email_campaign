/** Needs you's search, filters and sort, over the held, failed and credit cards already read. */
import { Flame, X } from "lucide-react";
import { useState } from "react";
import { countryName } from "../records/fields";
import { SOURCES } from "../records/query";
import type { Row } from "../records/data";
import { describeHold } from "../../lib/status";
import { choose, keep, readKept } from "../../lib/listState";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { Button } from "../../ui/core";
import { ChipToggle, Input, Select } from "../../ui/form";
import { ActiveChips, PhoneControls, Segmented, Sheet, SheetSelect, SortSheet, SwitchRow } from "../../ui/phone";
import { usePhone } from "../../ui/usePhone";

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
  fit: (a, b) => (b.fit_score ?? -1) - (a.fit_score ?? -1) || time(b.created_at) - time(a.created_at),
  oldest: (a, b) => time(a.updated_at) - time(b.updated_at),
  newest: (a, b) => time(b.created_at) - time(a.created_at),
  name: (a, b) => (a.name ?? a.domain).localeCompare(b.name ?? b.domain),
};

const SORT_KEYS: readonly Sort[] = ["fit", "oldest", "newest", "name"];
const text = (v: unknown) => (typeof v === "string" ? v : "");

/** The narrowing a link holds; the sort falls back to the one this device last chose. */
export function narrowFromLink(s: Record<string, unknown>): Narrow {
  const fit = Number(s.fit);
  return {
    q: text(s.q),
    hot: s.hot === true || s.hot === "true",
    fit: Number.isFinite(fit) && fit > 0 ? Math.min(100, fit) : 0,
    step: text(s.step),
    source: text(s.source),
    country: text(s.country),
    reason: text(s.reason),
    sort: choose(s.sort, readKept("needs-you").sort, SORT_KEYS, "fit"),
  };
}

/** The link params for a narrowing; what is open is left out, so the address stays short. */
export function narrowToLink(n: Narrow): Record<string, unknown> {
  keep("needs-you", "sort", n.sort === "fit" ? undefined : n.sort);
  return {
    q: n.q || undefined,
    hot: n.hot || undefined,
    fit: n.fit || undefined,
    step: n.step || undefined,
    source: n.source || undefined,
    country: n.country || undefined,
    reason: n.reason || undefined,
    sort: n.sort === "fit" ? undefined : n.sort,
  };
}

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
  const phone = usePhone();
  const [sheet, setSheet] = useState<"filters" | "sort" | null>(null);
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
  if (phone) {
    const sourceName = (v: string) => SOURCES[v as keyof typeof SOURCES] ?? v;
    type Chip = { key: string; label: string; off: Partial<Narrow> };
    const chips = ([
      value.hot && { key: "hot", label: job ? "Best matches" : "Hot", off: { hot: false } },
      value.fit > 0 && { key: "fit", label: `Fit ${value.fit}+`, off: { fit: 0 } },
      value.step && { key: "step", label: `Step: ${stepWord[value.step as (typeof STEPS)[number]] ?? value.step}`, off: { step: "" } },
      value.source && { key: "source", label: `Source: ${sourceName(value.source)}`, off: { source: "" } },
      value.country && { key: "country", label: `Country: ${countryName(value.country)}`, off: { country: "" } },
      value.reason && { key: "reason", label: `Reason: ${describeHold(value.reason as never, kind).label}`, off: { reason: "" } },
    ] as (Chip | false | "")[]).filter((c): c is Chip => !!c);
    const filtersOn = chips.length;
    const sorts = [
      { value: "fit", label: "Best fit" },
      { value: "oldest", label: "Waiting longest" },
      { value: "newest", label: "Newest" },
      { value: "name", label: "A to Z" },
    ];
    return (
      <div className="mb-4 space-y-0.5" role="search" aria-label={`Filter ${words.records.toLowerCase()}`}>
        <PhoneControls
          filterCount={filtersOn}
          sortLabel={sorts.find((o) => o.value === value.sort)?.label ?? "Best fit"}
          onFilters={() => setSheet("filters")}
          onSort={() => setSheet("sort")}
          search={<Input type="search" value={value.q} onChange={(e) => set({ q: e.target.value })} placeholder={`Search ${words.records.toLowerCase()}`} aria-label="Search" className="min-h-11 w-full" />}
        />
        <ActiveChips chips={chips.map((c) => ({ key: c.key, label: c.label, onRemove: () => set(c.off) }))} />
        {narrowed(value) && (
          <p className="px-1 pt-1 text-small text-muted" role="status">
            Showing {shown} of {total}.
          </p>
        )}
        <Sheet
          open={sheet === "filters"}
          title="Filters"
          onClose={() => setSheet(null)}
          footer={
            <>
              <Button variant="secondary" disabled={!filtersOn} onClick={() => onChange({ ...OPEN, q: value.q, sort: value.sort })}>
                Clear all
              </Button>
              <Button variant="primary" className="min-w-0 flex-1" onClick={() => setSheet(null)}>
                Show {shown} {(shown === 1 ? words.record : words.records).toLowerCase()}
              </Button>
            </>
          }
        >
          <div className="grid grid-cols-2 gap-2">
            <SheetSelect name="Step" on={value.step ? stepWord[value.step as (typeof STEPS)[number]] : undefined} value={value.step} onChange={(v) => set({ step: v ?? "" })}>
              {STEPS.map((s) => (
                <option key={s} value={s}>
                  {stepWord[s]}
                </option>
              ))}
            </SheetSelect>
            <SheetSelect name="Source" on={value.source ? sourceName(value.source) : undefined} value={value.source} onChange={(v) => set({ source: v ?? "" })}>
              {Object.entries(SOURCES).map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </SheetSelect>
            {countries.length > 1 && (
              <SheetSelect name="Country" on={value.country ? countryName(value.country) : undefined} value={value.country} onChange={(v) => set({ country: v ?? "" })}>
                {countries.map((c) => (
                  <option key={c} value={c}>
                    {countryName(c)}
                  </option>
                ))}
              </SheetSelect>
            )}
            {reasons.length > 1 && (
              <SheetSelect name="Reason" on={value.reason ? describeHold(value.reason as never, kind).label : undefined} value={value.reason} onChange={(v) => set({ reason: v ?? "" })}>
                {reasons.map((r) => (
                  <option key={r} value={r}>
                    {describeHold(r, kind).label}
                  </option>
                ))}
              </SheetSelect>
            )}
          </div>
          <p className="mt-6 mb-2 text-small font-semibold text-ink-2">Fit: N or more</p>
          <Segmented
            label="Fit"
            value={String(value.fit)}
            onChange={(v) => set({ fit: Number(v) })}
            options={[{ value: "0", label: "Any" }, ...[60, 70, 80, 90].map((n) => ({ value: String(n), label: `${n}+` }))]}
          />
          <div className="mt-4">
            <SwitchRow label={job ? "Best matches only" : "Hot only"} on={value.hot} onChange={(v) => set({ hot: v })} />
          </div>
        </Sheet>
        <SortSheet open={sheet === "sort"} onClose={() => setSheet(null)} keys={sorts} sort={value.sort} onSort={(k) => set({ sort: k as Sort })} />
      </div>
    );
  }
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
