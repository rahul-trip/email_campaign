import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";
import { StatusBadge, type StatusKind } from "../../ui/badges";
import { cx } from "../../lib/cx";
import type { Family, StatusInfo } from "../../lib/status";

const KIND: Record<Family, StatusKind> = { working: "working", attention: "check", good: "pass", stopped: "unknown", error: "fail" };

/** A server status as the kit's badge: always an icon and a word. */
export const InfoBadge = ({ info, className }: { info: StatusInfo; className?: string }) => <StatusBadge kind={KIND[info.family]} label={info.label} className={className} />;

/**
 * A card that folds. Details stay closed unless `open`; a section a person must see (the first)
 * starts open. Native <details> keeps keyboard and screen-reader behaviour for free.
 */
export function Fold({ title, summary, open, children, className }: { title: ReactNode; summary?: ReactNode; open?: boolean; children: ReactNode; className?: string }) {
  return (
    <details open={open} className={cx("card group", className)}>
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-3 rounded-card px-5 py-3 hover:bg-surface-2 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1">
          <span className="block text-heading font-semibold text-ink">{title}</span>
          {summary && <span className="block text-small text-muted">{summary}</span>}
        </span>
        <ChevronDown className="size-5 shrink-0 text-muted transition-transform duration-150 group-open:rotate-180" aria-hidden />
      </summary>
      <div className="border-t border-line p-5">{children}</div>
    </details>
  );
}

/** A small closed "Details" for what only staff or a curious person needs (vendors, ids). */
export function Details({ label = "Details", children }: { label?: string; children: ReactNode }) {
  return (
    <details className="group rounded-xl border border-line bg-surface">
      <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2 px-4 text-small font-semibold text-ink-2 hover:text-ink [&::-webkit-details-marker]:hidden">
        <ChevronDown className="size-4 transition-transform duration-150 group-open:rotate-180" aria-hidden />
        {label}
      </summary>
      <div className="border-t border-line p-4">{children}</div>
    </details>
  );
}

export const Th = ({ children, right }: { children?: ReactNode; right?: boolean }) => <th scope="col" className={cx("bg-surface-2 px-4 py-3 text-label font-semibold text-ink-2", right ? "text-right" : "text-left")}>{children}</th>;
export const Td = ({ children, right, className }: { children?: ReactNode; right?: boolean; className?: string }) => <td className={cx("px-4 py-3.5 align-top text-small text-ink", right && "tnum text-right", className)}>{children}</td>;

/** A table that scrolls sideways on a phone instead of breaking the page. */
export const TableWrap = ({ children }: { children: ReactNode }) => (
  <div className="relative overflow-x-auto">
    <table className="w-full min-w-[32rem] divide-y divide-line">{children}</table>
  </div>
);

/** The words for a failed request, never a stack or a code. */
export const problemText = (error: unknown): string => (error instanceof Error && error.message ? error.message : "Something went wrong. Try again.");

/** A dictionary noun inside a sentence: "Target profile" → "target profile", "ICP brief" stays. */
export const inSentence = (word: string): string => (/^[A-Z][a-z]/.test(word) && !/^[A-Z][a-z]+ [A-Z]/.test(word) ? word[0]!.toLowerCase() + word.slice(1) : word);
