import { useQuery } from "@tanstack/react-query";
import { Check, ChevronDown } from "lucide-react";
import type { ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { cx } from "../../lib/cx";
import { outcomeLabel, outcomesFor } from "../../lib/outcome";
import type { Mode } from "../../mode/dictionary";
import { PLAN_CHOICES, planChoice } from "../../lib/plan";
import { describe, describeHold, HOLD_REASONS, LEAD_STATUSES, leadStatus } from "../../lib/status";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { FilterMenu } from "../../ui/FilterMenu";
import { FilterPill } from "../../ui/nav";
import type { SearchBag } from "./data";
import { countryName, countryOptions } from "./fields";
import { CLEAR, listQuery, SOURCES, type FilterKey } from "./query";

export type ActiveFilter = { key: FilterKey; label: string; off: SearchBag };

/** The Outcome filter's words, in the workspace's own wording. */
const outcomeWords = (mode: Mode): Record<string, string> => ({
  any: "Any recorded",
  none: "Contacted, none recorded",
  ...Object.fromEntries(outcomesFor(mode).map((o) => [o, outcomeLabel(mode, o)])),
});

/** Each filter that is on (the tab and the search box aside), with its words and how to remove it. */
export function useActiveFilters(search: SearchBag): ActiveFilter[] {
  const { mode, words } = useMode();
  const kind = useKind();
  const query = listQuery(search);
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")), enabled: Boolean(query.campaign_id) });
  const plan = query.plan === "any" ? "has a plan" : query.plan ? planChoice(query.plan, kind) : undefined;
  const planned = query.plan_due === true ? (plan && query.plan !== "any" ? `${plan}, due now` : "Due now") : query.plan_due === false ? `${plan ?? "has a plan"}, not due` : plan;
  const labels: [FilterKey, string | undefined][] = [
    ["status", query.status && `Status: ${describe(leadStatus, query.status, kind).label}`],
    ["hold", query.hold_reason && `Paused: ${describeHold(query.hold_reason, kind).label}`],
    ["plan", planned && `Next step: ${planned}`],
    ["outcome", query.outcome && `Outcome: ${outcomeWords(mode)[query.outcome] ?? query.outcome}`],
    ["country", query.country && `Country: ${countryName(query.country)}`],
    ["source", query.source && `Source: ${SOURCES[query.source]}`],
    ["fit", query.min_fit !== undefined ? `Fit ${query.min_fit}+` : undefined],
    ["hot", query.hot ? (mode === "job" ? "Best matches" : "Hot") : undefined],
    ["added", query.added_days ? `Added ${query.added_days === 1 ? "today" : `in ${query.added_days} days`}` : undefined],
    ["roles", query.matching_roles ? "Matching roles" : undefined],
    ["campaign", query.campaign_id && `${words.criteriaShort}: ${campaigns.data?.find((c) => c.id === query.campaign_id)?.name ?? "one campaign"}`],
  ];
  return labels.flatMap(([key, label]) => (label ? [{ key, label, off: CLEAR[key] }] : []));
}

/**
 * One wrapping row of filters. A number is shown only where the server counts that choice
 * (`/api/companies/counts`: Hot, fit 70+, found by a search, matching roles).
 */
export function FilterBar({
  search,
  active,
  counts,
  set,
  children,
}: {
  search: SearchBag;
  active: ActiveFilter[];
  counts?: Schemas["FilterCountsOut"];
  set: (change: SearchBag) => void;
  children?: ReactNode;
}) {
  const { mode } = useMode();
  const kind = useKind();
  const query = listQuery(search);
  const labelOf = (key: FilterKey) => active.find((a) => a.key === key)?.label;
  const pick = (key: FilterKey, param: string, value: string | number | undefined) => set({ ...CLEAR[key], [param]: value });
  const counted = (label: string, n: number | undefined) => (n === undefined ? label : `${label} (${n})`);

  const plan = query.plan_due === true && !query.plan ? "due" : (query.plan ?? (query.plan_due === undefined ? "" : "due"));
  const fits = [60, 70, 80, 90, ...(query.min_fit !== undefined && ![60, 70, 80, 90].includes(query.min_fit) ? [query.min_fit] : [])];

  const toggle = (key: "hot" | "roles", label: string, on: boolean, count: number | undefined, reason: string) =>
    !on && count === 0 ? null : (
    <FilterPill label={label} selected={on} count={on ? counts?.total : count} onToggle={() => set(on ? CLEAR[key] : { ...CLEAR[key], [key]: true })} disabledReason={reason} />
  );

  return (
    <div className="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="Filters">
      <SelectPill name="Status" on={labelOf("status")} value={query.status ?? ""} onChange={(v) => pick("status", "status", v)}>
        {LEAD_STATUSES.map((s) => (
          <option key={s} value={s}>
            {describe(leadStatus, s, kind).label}
          </option>
        ))}
      </SelectPill>
      <SelectPill name="Paused" on={labelOf("hold")} value={query.hold_reason ?? ""} onChange={(v) => pick("hold", "hold", v)}>
        {HOLD_REASONS.map((h) => (
          <option key={h} value={h}>
            {describeHold(h, kind).label}
          </option>
        ))}
      </SelectPill>
      <SelectPill name="Next step" on={labelOf("plan")} value={plan} onChange={(v) => pick("plan", "plan", v)}>
        <option value="due">Due now</option>
        <option value="any">Has a plan</option>
        {PLAN_CHOICES.map((c) => (
          <option key={c} value={c}>
            {planChoice(c, kind)}
          </option>
        ))}
      </SelectPill>
      {(
        <SelectPill name="Outcome" on={labelOf("outcome")} value={query.outcome ?? ""} onChange={(v) => pick("outcome", "outcome", v)}>
          {["any", "none", ...outcomesFor(mode)].map((o) => (
            <option key={o} value={o}>
              {outcomeWords(mode)[o]}
            </option>
          ))}
        </SelectPill>
      )}
      <SelectPill name="Country" on={labelOf("country")} value={query.country ?? ""} onChange={(v) => pick("country", "country", v)}>
        {countryOptions(query.country).map((c) => (
          <option key={c.code} value={c.code}>
            {c.name}
          </option>
        ))}
      </SelectPill>
      <SelectPill name="Source" on={labelOf("source")} value={query.source ?? ""} onChange={(v) => pick("source", "source", v)}>
        {Object.entries(SOURCES).map(([value, label]) => (
          <option key={value} value={value} disabled={value === "discovery" && query.source !== value && counts?.source_discovery === 0}>
            {value === "discovery" && query.source !== value ? counted(label, counts?.source_discovery) : label}
          </option>
        ))}
      </SelectPill>
      <SelectPill name="Fit" on={labelOf("fit")} value={query.min_fit === undefined ? "" : String(query.min_fit)} onChange={(v) => pick("fit", "fit", v === undefined ? undefined : Number(v))}>
        {fits.map((n) => (
          <option key={n} value={n} disabled={n === 70 && query.min_fit !== 70 && counts?.min_fit_70 === 0}>
            {n === 70 && query.min_fit !== 70 ? counted("70 or more", counts?.min_fit_70) : `${n} or more`}
          </option>
        ))}
      </SelectPill>
      {toggle("hot", mode === "job" ? "Best matches" : "Hot", !!query.hot, counts?.hot, "None is a strong match right now")}
      {(mode === "job" || query.matching_roles) && toggle("roles", "Matching roles", !!query.matching_roles, counts?.matching_roles, "None has a matching open role")}
      {/* Only from a campaign's "See its …" link: shown while on, pressed again to take it off. */}
      {labelOf("campaign") && <FilterPill label={labelOf("campaign")!} selected onToggle={() => set(CLEAR.campaign)} />}
      <FilterPill label="Added this week" selected={query.added_days === 7} onToggle={() => set(query.added_days === 7 ? CLEAR.added : { ...CLEAR.added, added: 7 })} />
      <FilterMenu
        groups={[
          {
            key: "added",
            label: "Added",
            options: [
              { value: "1", label: "Today" },
              { value: "7", label: "This week" },
              { value: "30", label: "This month" },
            ],
          },
        ]}
        values={{
          added: query.added_days === undefined ? undefined : String(query.added_days),
        }}
        onApply={(v) => set({ added: v.added ? Number(v.added) : undefined })}
      />
      {children}
    </div>
  );
}

/** A pill that is a native select underneath: the phone's own picker, and the keyboard works. */
function SelectPill({ name, on, value, onChange, children }: { name: string; on?: string; value: string; onChange: (value: string | undefined) => void; children: ReactNode }) {
  return (
    <span
      className={cx(
        "relative inline-flex min-h-8 max-w-full items-center gap-1.5 rounded-full border pl-3 text-small font-medium transition-colors duration-150 has-[select:focus-visible]:outline-2 has-[select:focus-visible]:outline-offset-2 has-[select:focus-visible]:outline-primary pointer-coarse:min-h-11",
        on ? "border-primary bg-primary-soft pr-2.5 text-primary-on-soft" : "border-line-strong bg-surface pr-2.5 text-ink-2 hover:bg-surface-2",
      )}
    >
      {on && <Check className="size-3.5 shrink-0" aria-hidden />}
      <span aria-hidden className="truncate">
        {on ?? `${name}: Any`}
      </span>
      <ChevronDown className="size-3.5 shrink-0" aria-hidden />
      <select
        aria-label={on ? `${name} (now ${on})` : name}
        value={value}
        onChange={(e) => onChange(e.target.value || undefined)}
        className="absolute inset-0 size-full cursor-pointer appearance-none rounded-full bg-surface text-ink opacity-0"
      >
        <option value="">Any</option>
        {children}
      </select>
    </span>
  );
}
