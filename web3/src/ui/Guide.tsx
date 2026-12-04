/**
 * Where a job seeker is, and the one thing to do now.
 *
 * - `Guide` is one row on an everyday page: how far it is (a count, never a paragraph), a thin bar,
 *   and at most one button. `waiting` means the app is working, `failed` that a step did not work,
 *   `done` that nothing is left.
 * - `Steps` is the six steps of the setup in one row.
 *
 * What a page is for is its title and one line under it, not a text here.
 */
import { AlertCircle, ArrowRight, Check, Clock } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../lib/cx";

export type GuideState = "waiting" | "failed" | "done";

const LOOK = {
  todo: { icon: ArrowRight, tint: "text-primary", says: "" },
  waiting: { icon: Clock, tint: "text-working", says: "In progress" },
  failed: { icon: AlertCircle, tint: "text-error", says: "Stopped" },
  done: { icon: Check, tint: "text-good", says: "" },
};

export function Guide({ progress, share, state, action }: { progress: ReactNode; /** How much of it is done (0 to 1). */ share?: number; state?: GuideState; action?: ReactNode }) {
  const look = LOOK[state ?? "todo"];
  const Icon = look.icon;
  return (
    <section aria-label="Your guide" data-testid="guide" className="card relative mb-4 flex min-h-12 items-center gap-3 overflow-hidden py-1.5 pr-2 pl-4">
      <Icon className={cx("size-4 shrink-0", look.tint)} aria-hidden />
      <p role="status" className="max-w-none min-w-0 flex-1 text-body font-semibold text-ink">
        {look.says && <span className="sr-only">{look.says}: </span>}
        {progress}
      </p>
      {action && <div className="shrink-0">{action}</div>}
      {share !== undefined && (
        <span aria-hidden className="absolute inset-x-0 bottom-0 h-[3px] bg-surface-3">
          <span className="block h-full rounded-r-full bg-good-dot transition-[width] duration-700 motion-reduce:transition-none" style={{ width: `${Math.min(1, Math.max(0, share)) * 100}%` }} />
        </span>
      )}
    </section>
  );
}

/** The steps of the setup in one row. On a phone only the current one is named. */
export function Steps({ steps, step, done, action, note }: { steps: string[]; /** From 1. */ step: number; done: (step: number) => boolean; action?: ReactNode; /** One line under the row: why a step is still open. */ note?: ReactNode }) {
  return (
    <section aria-label="Your setup" data-testid="guide" className="card mb-4 flex flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3">
      <ol className="flex min-w-0 flex-1 basis-72 items-center gap-x-4 max-xl:gap-x-2">
        {steps.map((name, i) => {
          const here = i + 1 === step;
          const ticked = done(i + 1);
          return (
            <li key={name} aria-current={here ? "step" : undefined} className="flex items-center gap-2">
              <span className={cx("flex size-5 shrink-0 items-center justify-center rounded-full text-label font-semibold", ticked ? "bg-good-soft text-good" : here ? "bg-primary-soft text-primary-on-soft ring-1 ring-primary" : "bg-surface-3 text-ink-2")}>
                {ticked ? <Check className="size-3" aria-label="Done:" /> : i + 1}
              </span>
              <span className={cx("text-small whitespace-nowrap", here ? "font-semibold text-ink" : "text-muted max-xl:sr-only")}>{name}</span>
            </li>
          );
        })}
      </ol>
      {action}
      {note && (
        <p data-testid="setup-note" className="max-w-none basis-full text-small text-ink-2">
          {note}
        </p>
      )}
    </section>
  );
}
