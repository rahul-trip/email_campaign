import type { ReactNode } from "react";
import { Block, Card } from "../../ui/core";

export const LINK =
  "inline-flex min-h-8 items-center rounded-md text-body font-semibold text-primary-on-soft hover:underline disabled:opacity-50";

/** One section of Today: a card with its heading and, at the right, one short fact about it. */
export function Panel({
  id,
  title,
  aside,
  children,
  className = "p-5 sm:p-6",
}: {
  id: string;
  title: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Card as="section" className={className} aria-labelledby={id}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id={id} className="text-heading font-semibold text-ink">
          {title}
        </h2>
        {aside}
      </div>
      {children}
    </Card>
  );
}

/** Rows to come, the height of the rows that replace them. */
export function Rows({ n = 3, label }: { n?: number; label: string }) {
  return (
    <div role="status" aria-label={label} className="space-y-3">
      {Array.from({ length: n }, (_, i) => (
        <Block key={i} className="h-9" />
      ))}
    </div>
  );
}
