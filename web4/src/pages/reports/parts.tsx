import type { UseQueryResult } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Minus } from "lucide-react";
import { useId, type ReactNode } from "react";
import { cx } from "../../lib/cx";
import { Block, Card, ErrorState } from "../../ui/core";

/** A titled card: what it counts on the left, over what time on the right. */
export function Panel({ title, aside, children, className }: { title: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) {
  const id = useId();
  return (
    <Card as="section" aria-labelledby={id} className={cx("min-w-0 p-5 sm:p-6", className)}>
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id={id} className="text-heading font-semibold text-ink">
          {title}
        </h2>
        {aside && <div className="text-small text-muted">{aside}</div>}
      </div>
      {children}
    </Card>
  );
}

/** A panel's body while its read is on its way, or failed. */
export function Loaded<T>({ query, tall, children }: { query: UseQueryResult<T>; tall?: boolean; children: (data: T) => ReactNode }) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.isError) return <ErrorState onRetry={() => void query.refetch()} />;
  return <Block className={tall ? "h-48" : "h-28"} />;
}

/** Tints of the one chart colour, strongest first. Length and the number carry the value. */
export const TINTS = ["bg-primary", "bg-primary/60", "bg-primary/40", "bg-line-strong"] as const;

export function Bar({ share, tint = "bg-primary" }: { share: number; tint?: string }) {
  const width = `${Math.max(0, Math.min(1, share)) * 100}%`;
  return (
    <div aria-hidden className="h-2.5 overflow-hidden rounded-full bg-surface-3">
      <div className={cx("h-full rounded-full", tint)} style={{ width }} />
    </div>
  );
}

export function BarRow({ label, value, share, note, tint }: { label: ReactNode; value: ReactNode; share: number; note?: ReactNode; tint?: string }) {
  return (
    <li>
      <div className="flex items-baseline justify-between gap-x-3">
        <span className="min-w-0 text-body text-ink-2">{label}</span>
        <span className="tnum shrink-0 text-body font-semibold text-ink">{value}</span>
      </div>
      <div className="mt-1">
        <Bar share={share} tint={tint} />
      </div>
      {note && <div className="tnum mt-1 text-small text-muted">{note}</div>}
    </li>
  );
}

/** A number, its name, and a line saying what it counts and over what time. */
export function Tile({ label, value, of, children, className }: { label: string; value: ReactNode; of?: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <Card className={cx("flex min-w-0 flex-col gap-2 p-4", className)}>
      <div className="text-small text-muted">{label}</div>
      <div className="tnum text-stat font-semibold text-ink">
        {value}
        {of !== undefined && <span className="ml-1.5 text-body-lg font-normal text-muted">of {of}</span>}
      </div>
      <div className="tnum space-y-1 text-small text-ink-2">{children}</div>
    </Card>
  );
}

/** "Up 12% on the 30 days before": icon and words, so colour is never the only signal. */
export function Change({ now, before, days }: { now: number; before: number | null; days: number }) {
  if (before === null) return <div className="text-muted">No comparison</div>;
  const up = now > before;
  const Icon = now === before ? Minus : up ? ArrowUp : ArrowDown;
  const text =
    now === before
      ? `No change on the ${days} days before`
      : before === 0
        ? `Up from none in the ${days} days before`
        : `${up ? "Up" : "Down"} ${Math.round((Math.abs(now - before) / before) * 100)}% on the ${days} days before`;
  return (
    <div className="flex items-start gap-1">
      <Icon className="mt-1 size-3.5 shrink-0" aria-hidden />
      <span>{text}</span>
    </div>
  );
}
