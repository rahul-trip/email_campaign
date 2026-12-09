/** The Records list on a phone: its filter sheet, sort choices and company cards (below `sm`; desktop keeps the table). */
import { Link } from "@tanstack/react-router";
import { ChevronRight, Flame } from "lucide-react";
import { cx } from "../../lib/cx";
import { OUTCOME_LABELS, OUTCOMES } from "../../lib/outcome";
import { PLAN_CHOICES, planChoice } from "../../lib/plan";
import {
  describe,
  describeHold,
  HOLD_REASONS,
  LEAD_STATUSES,
  leadStatus,
} from "../../lib/status";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Button } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import {
  Segmented,
  Sheet,
  SheetSelect,
  SwitchRow,
  type SortChoice,
} from "../../ui/phone";
import { FAMILY_KIND, plainStatus, type Row, type SearchBag } from "./data";
import type { ActiveFilter } from "./FilterBar";
import { countryName, countryOptions } from "./fields";
import { matchedRole } from "./JobExtras";
import { CLEAR, listQuery, SOURCES, type FilterKey } from "./query";

/** Every sort key, and what each direction means for it. The first order is the server's own for that key. */
export const PHONE_SORTS: readonly SortChoice[] = [
  {
    value: "newest",
    label: "Newest",
    first: "Newest first",
    second: "Oldest first",
  },
  {
    value: "fit",
    label: "Best fit",
    first: "Best first",
    second: "Lowest first",
  },
  {
    value: "updated",
    label: "Recently updated",
    first: "Recent first",
    second: "Longest ago first",
  },
  { value: "name", label: "Name", first: "A to Z", second: "Z to A" },
  { value: "status", label: "Status", first: "A to Z", second: "Z to A" },
  { value: "country", label: "Country", first: "A to Z", second: "Z to A" },
  { value: "source", label: "Source", first: "A to Z", second: "Z to A" },
  {
    value: "priority",
    label: "Priority",
    first: "Highest first",
    second: "Lowest first",
  },
];
/** The order the server uses for each key when no direction is given. */
const DEFAULT_DIRECTION: Record<string, "asc" | "desc"> = {
  newest: "desc",
  fit: "desc",
  updated: "desc",
};
export const defaultDirection = (sort: string) =>
  DEFAULT_DIRECTION[sort] ?? "asc";

const SHEET_KEYS: FilterKey[] = [
  "status",
  "hold",
  "plan",
  "outcome",
  "country",
  "source",
  "fit",
  "hot",
  "roles",
  "added",
];

/** Filters in a bottom sheet. A change applies at once, so the button always says how many it shows. */
export function PhoneFilterSheet({
  open,
  onClose,
  search,
  active,
  total,
  set,
}: {
  open: boolean;
  onClose: () => void;
  search: SearchBag;
  active: ActiveFilter[];
  total: number | undefined;
  set: (change: SearchBag) => void;
}) {
  const { mode, words } = useMode();
  const kind = useKind();
  const query = listQuery(search);
  const labelOf = (key: FilterKey) =>
    active.find((a) => a.key === key)?.label.replace(/^[^:]+: /, "");
  const pick = (
    key: FilterKey,
    param: string,
    value: string | number | undefined,
  ) => set({ ...CLEAR[key], [param]: value });
  const plan =
    query.plan_due === true && !query.plan
      ? "due"
      : (query.plan ?? (query.plan_due === undefined ? "" : "due"));
  const fits = ["60", "70", "80", "90"];
  const fit = query.min_fit === undefined ? "any" : String(query.min_fit);
  const clearAll = () =>
    set(Object.assign({}, ...SHEET_KEYS.map((k) => CLEAR[k])));
  const on = SHEET_KEYS.some((k) => labelOf(k) !== undefined);
  const noun = words.records.toLowerCase();
  return (
    <Sheet
      open={open}
      title="Filters"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={clearAll} disabled={!on}>
            Clear all
          </Button>
          <Button
            variant="primary"
            className="min-w-0 flex-1"
            onClick={onClose}
          >
            {total === undefined
              ? `Show ${noun}`
              : `Show ${total.toLocaleString()} ${(total === 1 ? words.record : words.records).toLowerCase()}`}
          </Button>
        </>
      }
    >
      <div className="grid grid-cols-2 gap-2">
        <SheetSelect
          name="Status"
          on={labelOf("status")}
          value={query.status ?? ""}
          onChange={(v) => pick("status", "status", v)}
        >
          {LEAD_STATUSES.map((s) => (
            <option key={s} value={s}>
              {describe(leadStatus, s, kind).label}
            </option>
          ))}
        </SheetSelect>
        <SheetSelect
          name="Hold"
          on={labelOf("hold")}
          value={query.hold_reason ?? ""}
          onChange={(v) => pick("hold", "hold", v)}
        >
          {HOLD_REASONS.map((h) => (
            <option key={h} value={h}>
              {describeHold(h, kind).label}
            </option>
          ))}
        </SheetSelect>
        <SheetSelect
          name="Plan"
          on={labelOf("plan")}
          value={plan}
          onChange={(v) => pick("plan", "plan", v)}
        >
          <option value="due">Due now</option>
          <option value="any">Has a plan</option>
          {PLAN_CHOICES.map((c) => (
            <option key={c} value={c}>
              {planChoice(c, kind)}
            </option>
          ))}
        </SheetSelect>
        {(mode === "job" || query.outcome) && (
          <SheetSelect
            name="Outcome"
            on={labelOf("outcome")}
            value={query.outcome ?? ""}
            onChange={(v) => pick("outcome", "outcome", v)}
          >
            {["any", "none", ...OUTCOMES].map((o) => (
              <option key={o} value={o}>
                {o === "any"
                  ? "Any recorded"
                  : o === "none"
                    ? "Contacted, none recorded"
                    : OUTCOME_LABELS[o as keyof typeof OUTCOME_LABELS]}
              </option>
            ))}
          </SheetSelect>
        )}
        <SheetSelect
          name="Country"
          on={labelOf("country")}
          value={query.country ?? ""}
          onChange={(v) => pick("country", "country", v)}
        >
          {countryOptions(query.country).map((c) => (
            <option key={c.code} value={c.code}>
              {c.name}
            </option>
          ))}
        </SheetSelect>
        <SheetSelect
          name="Source"
          on={labelOf("source")}
          value={query.source ?? ""}
          onChange={(v) => pick("source", "source", v)}
        >
          {Object.entries(SOURCES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SheetSelect>
      </div>
      <p className="mt-6 mb-2 text-small font-semibold text-ink-2">
        Fit: N or more
      </p>
      <Segmented
        label="Fit"
        value={fit}
        onChange={(v) =>
          pick("fit", "fit", v === "any" ? undefined : Number(v))
        }
        options={[
          { value: "any", label: "Any" },
          ...fits.map((n) => ({ value: n, label: `${n}+` })),
        ]}
      />
      <div className="mt-4">
        <SwitchRow
          label={mode === "job" ? "Best matches" : "Hot"}
          on={!!query.hot}
          onChange={(v) => set(v ? { ...CLEAR.hot, hot: true } : CLEAR.hot)}
        />
        {(mode === "job" || query.matching_roles) && (
          <SwitchRow
            label="Matching roles"
            on={!!query.matching_roles}
            onChange={(v) =>
              set(v ? { ...CLEAR.roles, roles: true } : CLEAR.roles)
            }
          />
        )}
        <SwitchRow
          label="Added this week"
          on={query.added_days === 7}
          onChange={(v) => set(v ? { ...CLEAR.added, added: 7 } : CLEAR.added)}
        />
      </div>
    </Sheet>
  );
}

/** One company as a card: logo, name, roles, fit and status chips, one line on why, and a chevron. */
export function PhoneCard({ row }: { row: Row }) {
  const { mode } = useMode();
  const kind = useKind();
  const title = row.name ?? row.domain;
  const st = plainStatus(row, kind);
  const archived = !!row.archived_at;
  const role = mode === "job" ? matchedRole(row) : null;
  const roles = row.matching_roles;
  const why = role
    ? [role.title, role.where].filter(Boolean).join(" · ")
    : row.fit_reason ||
      [
        row.country_code ? countryName(row.country_code) : null,
        row.name ? row.domain : null,
      ]
        .filter(Boolean)
        .join(" · ");
  return (
    <li>
      <Link
        to="/leads/$companyId"
        params={{ companyId: row.id }}
        className="card flex items-center gap-3 p-3 hover:bg-surface-2"
        aria-label={title}
      >
        <LeadIcon
          domain={row.domain}
          name={title}
          size="lg"
          className="rounded-full"
        />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-heading font-semibold text-ink">
            {title}
          </span>
          <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
            {roles != null && (
              <span className="tnum text-small text-ink-2">
                {roles} {roles === 1 ? "role" : "roles"}
              </span>
            )}
            {row.fit_score == null && <span className="text-small text-ink-2">Not scored yet</span>}
            {row.fit_score != null && (
              <span className="tnum inline-flex min-h-6 items-center rounded-full bg-surface-2 px-2 text-label font-semibold text-ink-2">
                Fit {row.fit_score}
              </span>
            )}
            {row.hot && (
              <span
                className={cx(
                  "inline-flex min-h-6 items-center gap-1 rounded-full bg-attention-soft px-2 text-label font-semibold text-ink",
                )}
              >
                <Flame className="size-3.5 text-attention-dot" aria-hidden />{" "}
                {mode === "job" ? "Best match" : "Hot"}
              </span>
            )}
            {archived ? (
              <StatusBadge kind="unknown" label="Archived" />
            ) : (
              <StatusBadge kind={FAMILY_KIND[st.family]} label={st.label} />
            )}
          </span>
          {why && (
            <span className="mt-1 line-clamp-2 block text-small text-muted">
              {why}
            </span>
          )}
        </span>
        <ChevronRight className="size-5 shrink-0 text-faint" aria-hidden />
      </Link>
    </li>
  );
}
