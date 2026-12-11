import { cx } from "../lib/cx";

/** A small "New" label beside something recently added. */
export function NewChip({ className }: { className?: string }) {
  return <span className={cx("inline-flex min-h-6 shrink-0 items-center rounded-full bg-primary-soft px-2 text-label font-semibold text-primary-on-soft", className)}>New</span>;
}
