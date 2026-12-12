import { Link } from "@tanstack/react-router";
import { ChevronDown, Flame, Pencil } from "lucide-react";
import { useEffect, useState } from "react";
import { cx } from "../../lib/cx";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Block } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import { countryLabel, hasNoEmail, type Group, type Row } from "./data";

export const GRID = "grid items-start gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]";
/** The list hidden: a narrow rail with the button that brings it back, and the message at full width. */
export const RAIL_GRID = "grid items-start gap-6 lg:grid-cols-[3rem_minmax(0,1fr)]";

/** Where one message stands: an icon and a word, never colour alone. */
function StatePill({ state }: { state: string }) {
  if (state === "sent") return <StatusBadge kind="pass" label="Sent" />;
  if (state === "skipped") return <StatusBadge kind="unknown" label="Skipped" />;
  return (
    <span className="inline-flex min-h-6 shrink-0 items-center gap-1 rounded-full bg-surface-3 px-2.5 text-label font-semibold whitespace-nowrap text-ink-2">
      <Pencil className="size-3.5" aria-hidden />
      Drafted
    </span>
  );
}

function PersonRow({ row, active, onPick }: { row: Row; active: boolean; onPick: (id: string) => void }) {
  const { words } = useMode();
  return (
    <button
      type="button"
      onClick={() => onPick(row.item.id)}
      aria-current={active ? "true" : undefined}
      className={cx(
        "flex min-h-11 w-full items-center gap-3 border-l-4 py-3.5 pr-4 pl-4 text-left transition-colors duration-150 -outline-offset-2 active:bg-surface-3",
        active ? "border-primary bg-surface-2" : "border-transparent hover:bg-surface-2",
      )}
    >
      <span className="min-w-0 flex-1">
        <span className="block text-body font-semibold text-ink [overflow-wrap:anywhere]">{row.person ?? words.contact}</span>
        {row.title && <span className="block text-small text-ink-2 [overflow-wrap:anywhere]">{row.title}</span>}
      </span>
      <StatePill state={row.item.state} />
    </button>
  );
}

/**
 * Everyone written to, together under their company. One company is open at a time: the one whose
 * message is shown, unless another is opened. The name and logo open the company's page. On a
 * narrow screen it scrolls in its own box above the message.
 */
export function Queue({ groups, current, onPick, hideButton }: { groups: Group[]; current: string | undefined; onPick: (id: string) => void; /** The button that hides this list (wide screens). */ hideButton?: React.ReactNode }) {
  const { mode, words } = useMode();
  const currentGroup = groups.find((g) => g.rows.some((r) => r.item.id === current))?.id;
  // undefined: follow the message shown; null: all closed; else the company opened.
  const [open, setOpen] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    if (currentGroup) setOpen(currentGroup);
  }, [currentGroup]);
  const shown = open === undefined ? (currentGroup ?? groups[0]?.id) : open;
  const toggle = (g: Group) => {
    if (shown === g.id) return setOpen(null);
    setOpen(g.id);
    if (!g.rows.some((r) => r.item.id === current)) onPick(g.rows[0]!.item.id);
  };
  return (
    <nav id="linkedin-queue" aria-label={`${words.records} with messages`} data-tour="linkedin-queue" className="card max-h-80 overflow-y-auto lg:max-h-[calc(100vh-10rem)]">
      {hideButton && (
        <div className="sticky top-0 z-10 flex items-center justify-between gap-2 border-b border-line bg-surface py-1 pr-2 pl-5">
          <span className="tnum text-label font-semibold text-muted">
            {groups.length} {groups.length === 1 ? words.record.toLowerCase() : words.records.toLowerCase()}
          </span>
          {hideButton}
        </div>
      )}
      <ul className="divide-y divide-line">
        {groups.map((g) => {
          const head = g.rows[0]!;
          const name = head.company_name ?? head.domain;
          const isOpen = shown === g.id;
          const people = `queue-${g.id}`;
          return (
            <li key={g.id}>
              <div className={cx("flex items-center gap-3 bg-bg px-5 py-3 text-small font-semibold text-ink-2", isOpen && "border-b border-line")}>
                <Link to="/leads/$companyId" params={{ companyId: g.id }} tabIndex={-1} aria-hidden className="shrink-0">
                  <LeadIcon domain={head.domain} name={head.company_name} />
                </Link>
                <h2 className="min-w-0 [overflow-wrap:anywhere]">
                  {head.hot && <Flame className="mr-1 inline size-3.5 align-[-2px] text-attention-dot" aria-label={mode === "job" ? "Best match" : "Hot"} />}
                  <Link to="/leads/$companyId" params={{ companyId: g.id }} className="text-ink hover:underline">
                    {name}
                  </Link>
                </h2>
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={people}
                  aria-label={`${isOpen ? "Hide" : "Show"} people at ${name}`}
                  onClick={() => toggle(g)}
                  className="flex min-h-11 min-w-0 flex-1 items-center justify-end gap-2 text-left font-normal text-muted -outline-offset-2"
                >
                  <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">
                    {head.fit_score != null && <span className="tnum">score {head.fit_score}</span>}
                    {head.country_code && <span> · {countryLabel(head.country_code)}</span>}
                    {hasNoEmail(head) && <span> · {mode === "job" ? "no address" : "no email"}</span>}
                  </span>
                  {!isOpen && <span className="tnum shrink-0">{g.rows.length}</span>}
                  <ChevronDown className={cx("size-4 shrink-0 transition-transform duration-150", isOpen && "rotate-180")} aria-hidden />
                </button>
              </div>
              {isOpen && (
                <ul id={people} className="divide-y divide-line">
                  {g.rows.map((row) => (
                    <li key={row.item.id}>
                      <PersonRow row={row} active={row.item.id === current} onPick={onPick} />
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function Skeleton() {
  return (
    <div className={GRID} aria-busy="true" aria-label="Loading">
      <div className="space-y-2">
        {[0, 1, 2, 3].map((i) => (
          <Block key={i} className="h-20" />
        ))}
      </div>
      <Block className="h-96" />
    </div>
  );
}
