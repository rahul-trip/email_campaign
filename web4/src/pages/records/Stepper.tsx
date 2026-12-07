import { AlertTriangle, Check, CircleSlash, Clock, Hourglass, Loader } from "lucide-react";
import { cx } from "../../lib/cx";
import { STAGES } from "../../lib/pipeline";
import { openJourney } from "./calls";
import type { Company } from "./data";

/** Each shared step's stage in the Journey, where a click on the step goes. */
const JOURNEY_STAGE: Record<string, string> = { discovery: "intake", research: "research", qualification: "qualification", contact: "people", copy: "copy", review: "review", mailbox: "outreach" };

const FAILED_STAGE: Record<string, string> = { research: "research", gate: "qualification", contacts: "contact", email: "contact", copy: "copy", deliver: "mailbox" };
const HOLD_STAGE: Record<string, string> = { catch_all_unverified: "contact", catch_all_resolving: "contact" };
/** Statuses where the record stopped for good at one stage: screened out, or its draft turned down. */
const STOPPED_STAGE: Record<string, string> = { disqualified: "qualification", rejected: "review" };

type Where = { index: number | null; problem: boolean; stopped: boolean };

/** Where this one record is: the shared stages, finished ones ticked, the problem stage in amber. */
export function stageOf(c: Pick<Company, "status" | "failed_stage" | "hold_reason">): Where {
  const byId = (id: string) => STAGES.findIndex((s) => s.id === id);
  if (c.status === "failed") return { index: byId(FAILED_STAGE[c.failed_stage ?? ""] ?? "research"), problem: true, stopped: false };
  if (c.status === "held") return { index: byId(HOLD_STAGE[c.hold_reason ?? ""] ?? "copy"), problem: true, stopped: false };
  if (STOPPED_STAGE[c.status]) return { index: byId(STOPPED_STAGE[c.status]!), problem: false, stopped: true };
  const index = STAGES.findIndex((s) => s.statuses?.includes(c.status));
  return { index: index < 0 ? null : index, problem: false, stopped: false };
}

type State = "done" | "now" | "problem" | "stopped" | "waiting" | "pending";
const WORD: Record<State, string> = { done: "Done", now: "Now", problem: "Needs you", stopped: "Stopped", waiting: "Waiting", pending: "Pending" };
const ICON: Record<State, typeof Check> = { done: Check, now: Loader, problem: AlertTriangle, stopped: CircleSlash, waiting: Hourglass, pending: Clock };
const TILE: Record<State, string> = {
  done: "border-line bg-surface-2",
  now: "border-working-dot bg-working-soft",
  problem: "border-attention-dot bg-attention-soft",
  stopped: "border-line-strong bg-surface-2",
  waiting: "border-line bg-surface",
  pending: "border-line bg-surface",
};
const CHIP: Record<State, string> = {
  done: "text-good",
  now: "text-working",
  problem: "font-semibold text-attention",
  stopped: "text-ink-2",
  waiting: "text-muted",
  pending: "text-faint",
};

/**
 * The seven shared stages as numbered steps (01 Discovery ... 07 Mailbox draft), each with one
 * word for where this record is: Done, Now, Needs you, Stopped, Waiting (the next one) or Pending.
 * Read from the record's status only. Each step opens its stage in the Journey section below,
 * which has the dates, what happened and the credits.
 */
export function RecordStepper({ company, words }: { company: Company; words: { record: string } }) {
  const { index, problem, stopped } = stageOf(company);
  const finishedAll = company.status === "completed" || company.status === "replied" || company.status === "in_sequence";
  const step = index === null ? null : Math.min(index + 1, STAGES.length);
  const stateOf = (i: number): State => {
    if (index === null) return "pending";
    if (i < index || (finishedAll && i === index)) return "done";
    if (i === index) return stopped ? "stopped" : problem ? "problem" : "now";
    return i === index + 1 && !stopped ? "waiting" : "pending";
  };
  return (
    <section aria-labelledby="pipeline" className="card mb-5 p-5">
      <div className="mb-4 flex items-baseline justify-between gap-3">
        <h2 id="pipeline" className="text-heading font-semibold text-ink">
          {words.record} pipeline
        </h2>
        {step !== null && <span className="tnum text-small text-muted">{finishedAll ? "All steps done" : `Step ${step} of ${STAGES.length}`}</span>}
      </div>
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-7" aria-label="Where this stands">
        {STAGES.map((stage, i) => {
          const state = stateOf(i);
          const Icon = ICON[state];
          // A record added by hand, imported or referred never went through Discovery.
          const word = stage.id === "discovery" && state === "done" && company.source !== "discovery" ? "Added" : WORD[state];
          const current = index === i && !finishedAll;
          return (
            <li key={stage.id} aria-current={current ? "step" : undefined} className="min-w-0">
              <button
                type="button"
                onClick={() => openJourney(JOURNEY_STAGE[stage.id])}
                className={cx("h-full w-full rounded-lg border px-3 py-2.5 text-left transition-colors hover:border-line-strong focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:outline-none", TILE[state])}
              >
                <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                  <span className="tnum text-small text-muted">{String(i + 1).padStart(2, "0")}</span>
                  <span className={cx("inline-flex items-center gap-1 text-small", CHIP[state])}>
                    <Icon className="size-3.5 shrink-0" aria-hidden /> {word}
                  </span>
                </span>
                <span className={cx("mt-1 block text-body font-semibold break-words", state === "pending" || state === "waiting" ? "text-ink-2" : "text-ink")}>{stage.label}</span>
                <span className="sr-only">, show in the Journey</span>
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
