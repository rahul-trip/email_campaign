import type { ReactNode } from "react";
import type { Schemas } from "../api/client";
import { Card, Skeleton } from "./compat";
import { percent } from "../lib/format";

type Writing = Schemas["WritingQualityOut"];

/** The rate is the server's: the first-try rate leaves out drafts written before attempts were recorded, so it is null when none was measured. */
function Row({ label, n, total, rate, bar, noun, testId }: { label: string; n: number; total: number; rate: number | null; bar: string; noun?: string; testId: string }) {
  const s = rate;
  return (
    <li data-testid={testId}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-body">
        <span>
          <span className="text-muted">{label}:</span>{" "}
          <span className="tnum font-semibold text-ink">
            {n} of {total}
            {noun ? ` ${noun}` : ""}
          </span>
        </span>
        <span className="tnum text-small font-semibold text-ink">{percent(s)}</span>
      </div>
      <div aria-hidden className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-3">
        <div className={`h-full rounded-full ${bar}`} style={{ width: `${Math.min(1, s ?? 0) * 100}%` }} />
      </div>
    </li>
  );
}

/**
 * How good the writer's drafts were as first written, over the last 30 days: drafts it got right
 * first time, and drafts that reached Review flagged. Reports shows one workspace's; the admin
 * overview the whole platform's.
 */
export function WritingQualityCard({
  data,
  pending,
  noun = "drafts",
  tickLabel = "Needed your tick",
  meaning,
  action,
  tour,
  className,
}: {
  data: Writing | undefined;
  pending: boolean;
  /** "drafts", or "notes" for a job seeker. */
  noun?: string;
  tickLabel?: string;
  meaning?: ReactNode;
  /** What to do next, shown under the figures when some drafts were flagged. */
  action?: ReactNode;
  tour?: string;
  className?: string;
}) {
  const days = data?.window_days ?? 30;
  return (
    <Card
      tour={tour}
      title="Writing quality"
      subtitle={meaning ?? `${noun[0].toUpperCase()}${noun.slice(1)} the writer got right first time, and ${noun} that reached Review flagged for you to check.`}
      actions={<span className="text-small text-muted">Last {days} days</span>}
      className={className}
    >
      {pending ? (
        <Skeleton />
      ) : !data || data.drafts === 0 ? (
        <p data-testid="writing-quality-empty" className="text-small text-muted">
          No {noun} written in the last {days} days.
        </p>
      ) : (
        <>
          <ul className="grid gap-x-8 gap-y-3 md:grid-cols-2">
            <Row testId="writing-first-try" label="First try" n={data.first_try} total={data.measured} rate={data.first_try_rate} bar="bg-good" noun={noun} />
            <Row testId="writing-flagged" label={tickLabel} n={data.flagged} total={data.drafts} rate={data.flagged_rate} bar="bg-attention" />
          </ul>
          {data.measured < data.drafts && (
            <p data-testid="writing-untracked" className="mt-2 text-small text-muted">
              {noun[0].toUpperCase()}
              {noun.slice(1)} written before this was tracked aren&apos;t counted.
            </p>
          )}
          {data.flagged > 0 && action && <div className="mt-3 text-small">{action}</div>}
        </>
      )}
    </Card>
  );
}
