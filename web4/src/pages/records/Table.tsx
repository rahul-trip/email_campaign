import { Link } from "@tanstack/react-router";
import { Archive, ArchiveRestore, ChevronRight, Flame, Info } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../../lib/cx";
import { describe, emailStatus } from "../../lib/status";
import { ago, plainError, shortDay } from "../../lib/format";
import { OUTCOME_CHIP } from "../../lib/outcome";
import { planChoice, planText, type Plan } from "../../lib/plan";
import { useKind, type Kind } from "../../lib/words";
import type { Mode } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { ScoreChip, StatusBadge } from "../../ui/badges";
import { Button, buttonClass } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import { FAMILY_KIND, plainStatus, type Row } from "./data";
import { countryName } from "./fields";
import { matchedRole } from "./JobExtras";


/** Every column, in order, with its width: change the layout here. */
function columns(mode: Mode): { key: string; width: string }[] {
  return [
    { key: "select", width: "1.5rem" },
    { key: "record", width: "minmax(9rem,1.8fr)" },
    { key: "status", width: "13.5rem" },
    { key: "fit", width: "2.5rem" },
    { key: "plan", width: "minmax(9rem,1.2fr)" },
    ...(mode === "job" ? [{ key: "outcome", width: "minmax(5rem,1fr)" }] : []),
    { key: "credits", width: "4.5rem" },
    { key: "actions", width: "4.5rem" },
  ];
}
const GRID = "grid items-center gap-x-4 px-4";
const gridStyle = (mode: Mode) => ({ gridTemplateColumns: columns(mode).map((c) => c.width).join(" ") });

type RowProps = { row: Row; selected: boolean; onSelect: (on: boolean) => void; readOnly: boolean; busy: boolean; onArchive: () => void };

export function RecordTable({ rows, dimmed, rowProps, footer }: { rows: Row[]; dimmed: boolean; rowProps: (row: Row) => Omit<RowProps, "row">; footer?: ReactNode }) {
  const { mode, words } = useMode();
  const creditsTip = `AI credits used on this ${words.record.toLowerCase()}`;
  return (
    <div className={cx("card overflow-hidden", dimmed && "opacity-60")}>
      <div style={gridStyle(mode)} className={cx(GRID, "hidden border-b border-line bg-surface-2 py-3 text-small font-semibold text-ink-2 lg:grid")}>
        <span aria-hidden />
        <span>{words.record}</span>
        <span>Status</span>
        <span title={words.score}>Fit</span>
        <span>Plan</span>
        {mode === "job" && <span>Outcome</span>}
        <span className="inline-flex items-center justify-end gap-1" title={creditsTip}>
          Credits
          <Info className="size-3.5 text-muted" aria-hidden />
          <span className="sr-only">: {creditsTip}</span>
        </span>
        <span className="sr-only">Actions</span>
      </div>
      <ul className="divide-y divide-line">
        {rows.map((row) => (
          <RecordRow key={row.id} row={row} {...rowProps(row)} />
        ))}
      </ul>
      {footer && <div className="border-t border-line bg-surface-2 px-4 py-3">{footer}</div>}
    </div>
  );
}

function RecordRow({ row, selected, onSelect, readOnly, busy, onArchive }: RowProps) {
  const { mode } = useMode();
  const kind = useKind();
  const title = row.name ?? row.domain;
  const st = plainStatus(row, kind);
  const archived = !!row.archived_at;
  // Email failed but a LinkedIn message is written: the way in is on that page.
  const linkedin = !archived && row.has_linkedin && row.status === "failed" && (row.failure_kind === "no_email" || row.failure_kind === "no_person");
  const status = (
    <div className="flex min-w-0 flex-col items-start gap-1">
      {archived ? <StatusBadge kind="unknown" label="Archived" /> : <StatusBadge kind={FAMILY_KIND[st.family]} label={st.label} />}
      {!archived && row.status === "failed" && plainError(row.last_error) && <p className="line-clamp-2 text-small break-words text-muted">{plainError(row.last_error)}</p>}
      {linkedin && (
        <Link to="/linkedin" className="text-small font-semibold text-primary hover:underline">
          Use LinkedIn path
        </Link>
      )}
    </div>
  );
  const plan = row.plan ? <PlanChip plan={row.plan} kind={kind} /> : <Nothing say="No plan" />;
  const outcome = row.outcome ? <span className="text-small text-ink">{OUTCOME_CHIP[row.outcome.outcome]}</span> : <Nothing say="No outcome recorded" />;
  const used = row.summary ? <Credits milli={row.summary.credits_milli} /> : <Nothing say="Not known" />;
  // The box is drawn at 20px; the label around it makes the target 24px (WCAG 2.2 target size).
  const select = (className: string) => (
    <label className={cx("inline-flex size-6 shrink-0 cursor-pointer items-center justify-center", className)}>
      <input type="checkbox" checked={selected} onChange={(e) => onSelect(e.target.checked)} aria-label={`Select ${title}`} className="size-5 cursor-pointer accent-primary pointer-coarse:size-6" />
    </label>
  );
  const role = mode === "job" ? matchedRole(row) : null;
  // The person found here and how sure we are of their address, as the old list showed.
  const who = row.summary?.contact_name;
  const contact = who ? [who, row.summary?.email_status ? `email ${describe(emailStatus, row.summary.email_status, kind).label.toLowerCase()}` : null].filter(Boolean).join(" · ") : null;
  const name = (className: string) => (
    <div className="flex min-w-0 items-start gap-3">
      <LeadIcon domain={row.domain} name={title} />
      <div className="min-w-0 flex-1">
        {row.hot && <Flame className="mr-1 inline size-3.5 align-[-2px] text-attention-dot" aria-label={mode === "job" ? "Best match" : "Hot"} />}
        <Link to="/leads/$companyId" params={{ companyId: row.id }} className={cx("font-semibold break-words text-ink hover:text-primary", className)}>
          {title}
        </Link>
        {role && (
          <p className="text-small break-words text-ink-2">
            {[role.title, role.where, role.published ? `posted ${ago(role.published)}` : null].filter(Boolean).join(" · ")}
          </p>
        )}
        <p className="text-small break-words text-muted">{subline(row)}</p>
        {contact && <p className="text-small break-words text-ink-2">{contact}</p>}
      </div>
    </div>
  );
  const actions: ReactNode = (
    <div className="flex items-center justify-end gap-1">
      {!readOnly && (
        <Button size="sm" variant="tertiary" busy={busy} onClick={onArchive} aria-label={`${archived ? "Restore" : "Archive"} ${title}`} title={archived ? "Restore" : "Archive"} className="!px-2">
          {!busy && (archived ? <ArchiveRestore className="size-4" aria-hidden /> : <Archive className="size-4" aria-hidden />)}
        </Button>
      )}
      <Link to="/leads/$companyId" params={{ companyId: row.id }} aria-label={`Open ${title}`} className={buttonClass("tertiary", "sm", "!px-2")}>
        <ChevronRight className="size-4" aria-hidden />
      </Link>
    </div>
  );
  const fact = (label: string, value: ReactNode) => (
    <div key={label} className="min-w-0">
      <dt className="text-label font-semibold text-muted">{label}</dt>
      <dd className="mt-0.5 text-small text-ink">{value}</dd>
    </div>
  );
  return (
    <li className={cx(selected && "bg-primary-soft")}>
      <article aria-label={title} className="flex flex-col gap-2 px-4 py-4 lg:hidden">
        <div className="flex items-start gap-3">
          {select("mt-0.5")}
          <div className="min-w-0 flex-1">{name("text-heading")}</div>
          <ScoreChip value={row.fit_score} />
        </div>
        {status}
        <dl className={cx("grid gap-x-4 gap-y-2", mode === "job" ? "grid-cols-2" : "grid-cols-[1fr_auto]")}>
          {fact("Plan", plan)}
          {mode === "job" && fact("Outcome", outcome)}
          {fact("Credits", used)}
        </dl>
        {actions}
      </article>
      <div style={gridStyle(mode)} className={cx(GRID, "hidden py-4 lg:grid")}>
        {select("")}
        {name("text-body")}
        {status}
        <span className="tnum text-body font-semibold text-ink">{row.fit_score ?? <Nothing say="Not scored" />}</span>
        <div className="min-w-0">{plan}</div>
        {mode === "job" && <div className="min-w-0">{outcome}</div>}
        <div className="text-right text-body text-ink">{used}</div>
        {actions}
      </div>
    </li>
  );
}

/**
 * Country and website, and how many of a job seeker's open roles match. The matching role (where
 * it is, when its board posted it) has its own line above. The server holds no city, salary or stage.
 */
const subline = (row: Row) =>
  [
    row.country_code ? countryName(row.country_code) : "Country not known",
    row.name ? row.domain : null,
    row.matching_roles != null ? `${row.matching_roles} matching ${row.matching_roles === 1 ? "role" : "roles"}` : null,
  ]
    .filter(Boolean)
    .join(" · ");

const Nothing = ({ say }: { say: string }) => (
  <span className="text-faint">
    <span aria-hidden>—</span>
    <span className="sr-only">{say}</span>
  </span>
);

/** "Approve · due today", as a chip. The person's note is the tooltip. */
function PlanChip({ plan, kind }: { plan: Plan; kind: Kind }) {
  const choice = plan.choice === "approve" ? "Approve" : plan.choice === "linkedin" ? "LinkedIn message" : planChoice(plan.choice, kind);
  let date: string | null = null;
  if (plan.until) {
    const until = new Date(plan.until);
    const now = new Date();
    if (until > now) date = `${plan.choice === "wait" || plan.choice === "skip" ? "until" : "due"} ${shortDay(plan.until)}`;
    else date = until.toDateString() === now.toDateString() ? "due today" : `due since ${shortDay(plan.until)}`;
  }
  return (
    <span title={planText(plan, kind)} className="inline-block max-w-full rounded-lg border border-line-strong bg-surface-2 px-2.5 py-1 text-small text-ink">
      {date ? `${choice} · ${date}` : choice}
    </span>
  );
}

/** Thousandths of a credit, to one decimal; a little is never shown as none. */
function Credits({ milli }: { milli: number }) {
  const text = milli > 0 && milli < 50 ? "<0.1" : (milli / 1000).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return <span className="tnum">{text}</span>;
}
