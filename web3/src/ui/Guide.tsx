/**
 * The guide on every job-seeker screen: what the person gets, where they are, and the one thing to
 * do now. The screen's own controls stay outside it; `action` is for a button that has no other home.
 *
 * - Nothing there yet: no `state`; `now` says how to get the first one.
 * - `waiting`: the app is working; `now` says what it is doing and that nothing is needed.
 * - `failed`: the step did not work; `now` says why in plain words and how to go on.
 */
import { AlertCircle, ArrowRight, Check, Clock } from "lucide-react";
import { useId, type ReactNode } from "react";
import { cx } from "../lib/cx";

type GuideProps = {
  /** What you get: one short sentence each. */
  value: string[];
  /** Every step, in order. */
  steps: string[];
  /** The step the person is on, from 1. One past the last step means all are done. */
  step: number;
  /** Which steps are really done, when they need not be done in order. Without it, the ones before `step` are. */
  done?: (step: number) => boolean;
  state?: "waiting" | "failed";
  /** The one next action. */
  now: ReactNode;
  /** What happens after it. */
  then: ReactNode;
  action?: ReactNode;
};

const NOW = {
  todo: { icon: ArrowRight, box: "border-primary-line bg-primary-soft", tint: "text-primary", says: "" },
  waiting: { icon: Clock, box: "border-line bg-working-soft", tint: "text-working", says: "In progress" },
  failed: { icon: AlertCircle, box: "border-line bg-error-soft", tint: "text-error", says: "Did not work" },
};

export function Guide({ value, steps, step, done: isDone, state, now, then, action }: GuideProps) {
  const id = useId();
  const look = NOW[state ?? "todo"];
  const Icon = look.icon;
  const current = steps[step - 1];
  const heading = "text-body font-semibold text-ink";
  return (
    <section aria-label="Your guide" className="card @container space-y-5 p-4 sm:p-5">
      <div>
        <h2 className={heading}>What you get</h2>
        <ul className="mt-2 space-y-1.5 text-body text-ink-2">
          {value.map((line) => (
            <li key={line} className="flex gap-2.5">
              <Check className="mt-1 size-4 shrink-0 text-good" aria-hidden />
              <span className="max-w-[70ch] text-pretty">{line}</span>
            </li>
          ))}
        </ul>
      </div>

      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
          <h2 id={id} className={heading}>
            Where you are
          </h2>
          <p className="tnum text-body text-muted">
            {current ? `Step ${step} of ${steps.length}` : `All ${steps.length} steps done`}
            {current && look.says && <span className={cx("font-semibold", look.tint)}> · {look.says}</span>}
          </p>
        </div>
        <ol aria-labelledby={id} className="mt-3 grid gap-x-2 gap-y-3 @2xs:grid-cols-2 @sm:grid-cols-3 @3xl:grid-cols-6">
          {steps.map((name, i) => {
            const here = i + 1 === step;
            const done = !here && (isDone ? isDone(i + 1) : i + 1 < step);
            return (
              <li key={name} aria-current={here ? "step" : undefined}>
                <span aria-hidden className={cx("block h-1 rounded-full", done ? "bg-good-dot" : here ? (state === "failed" ? "bg-error-dot" : "bg-primary") : "bg-surface-3")} />
                <span className={cx("mt-1.5 flex items-center gap-1.5 text-body", here ? "font-semibold text-ink" : "text-muted")}>
                  {done ? <Check className="size-4 shrink-0 text-good" aria-label="Done:" /> : <span className="tnum">{i + 1}.</span>}
                  {name}
                </span>
              </li>
            );
          })}
        </ol>
      </div>

      <div aria-live="polite" className={cx("rounded-xl border p-4", look.box)}>
        <h2 className={cx("flex items-center gap-2", heading)}>
          <Icon className={cx("size-4 shrink-0", look.tint)} aria-hidden />
          What to do now
        </h2>
        <p className="mt-1.5 text-body text-ink">{now}</p>
        <p className="mt-1 text-body text-ink-2">{then}</p>
        {action && <div className="mt-3">{action}</div>}
      </div>
    </section>
  );
}
