import { Flame, Pencil } from "lucide-react";
import { cx } from "../../lib/cx";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Block } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import { countryLabel, hasNoEmail, type Group, type Row } from "./data";

export const GRID = "grid items-start gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]";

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

/** Everyone written to, together under their company. On a narrow screen it scrolls in its own box above the message. */
export function Queue({ groups, current, onPick }: { groups: Group[]; current: string | undefined; onPick: (id: string) => void }) {
  const { mode, words } = useMode();
  return (
    <nav aria-label={`${words.records} with messages`} data-tour="linkedin-queue" className="card max-h-80 overflow-y-auto lg:max-h-[calc(100vh-10rem)]">
      <ul className="divide-y divide-line">
        {groups.map((g) => {
          const head = g.rows[0]!;
          return (
            <li key={g.id}>
              <h2 className="flex items-center gap-3 border-b border-line bg-bg px-5 py-3 text-small font-semibold text-ink-2">
                <LeadIcon domain={head.domain} name={head.company_name} />
                <span className="min-w-0 [overflow-wrap:anywhere]">
                  {head.hot && <Flame className="mr-1 inline size-3.5 align-[-2px] text-attention-dot" aria-label={mode === "job" ? "Best match" : "Hot"} />}
                  {head.company_name ?? head.domain}
                  {head.fit_score != null && <span className="tnum"> · score {head.fit_score}</span>}
                  {head.country_code && <span> · {countryLabel(head.country_code)}</span>}
                  {hasNoEmail(head) && <span className="font-normal text-muted"> · {mode === "job" ? "no address" : "no email"}</span>}
                </span>
              </h2>
              <ul className="divide-y divide-line">
                {g.rows.map((row) => (
                  <li key={row.item.id}>
                    <PersonRow row={row} active={row.item.id === current} onPick={onPick} />
                  </li>
                ))}
              </ul>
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
