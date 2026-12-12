/** One row of the notice board: its kind, title, who and how long ago, its status, and on hover or keyboard focus its quick action and Done. */
import { Check } from "lucide-react";
import { forwardRef, type ReactNode } from "react";
import { kindLabel, type ConversationItem } from "../../lib/conversations";
import { ago, shortDay } from "../../lib/format";
import { cx } from "../../lib/cx";
import { ConversationStatus, KindChip } from "../../ui/ConversationStatus";
import { Button } from "../../ui/core";
import { Tooltip } from "../../ui/Tooltip";

export type Quick = { label: string; run: () => void } | null;

type Props = {
  item: ConversationItem;
  open: boolean;
  onOpen: () => void;
  quick?: Quick;
  onDone?: () => void;
  checked?: boolean;
  onCheck?: (on: boolean) => void;
  /** "Closed 10 Dec" in the Done list, in place of how long it waited. */
  closed?: boolean;
  extra?: ReactNode;
};

export const BoardRow = forwardRef<HTMLButtonElement, Props>(function BoardRow({ item, open, onOpen, quick, onDone, checked, onCheck, closed, extra }, ref) {
  const who = item.type === "issue" ? (item.count ? `${item.count} ${item.count === 1 ? "time" : "times"}` : "Platform") : item.type === "invite" ? "From the invite page" : (item.workspace_name ?? "No workspace");
  const when = closed ? `Closed ${shortDay(item.updated_at)}` : ago(item.updated_at);
  return (
    <li className={cx("group relative flex items-start gap-3 border-b border-line px-4 py-3 last:border-b-0", open ? "bg-primary-soft before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-primary" : "hover:bg-surface-2")}>
      {onCheck && (
        <input type="checkbox" checked={Boolean(checked)} onChange={(e) => onCheck(e.target.checked)} aria-label={`Select: ${item.title}`} className="mt-1.5 size-4 shrink-0 accent-[var(--primary)]" />
      )}
      <button ref={ref} type="button" onClick={onOpen} aria-current={open ? "true" : undefined} data-row={item.id} className="min-w-0 flex-1 rounded-lg text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary">
        <span className="flex flex-wrap items-center gap-2">
          <KindChip label={kindLabel(item)} />
          <span className="min-w-0 flex-1 truncate text-body font-semibold text-ink">{item.title}</span>
        </span>
        <span className="mt-0.5 block truncate text-small text-muted">
          {who} · {when}
          {item.has_screenshot ? " · screenshot" : ""}
        </span>
      </button>
      <div className="flex shrink-0 items-center gap-1.5">
        {/* The quick action shows on hover and whenever focus is in the row, so a keyboard reaches it too. */}
        {(quick || onDone) && (
          <div className="flex items-center gap-1 opacity-0 transition-opacity duration-150 group-focus-within:opacity-100 group-hover:opacity-100 pointer-coarse:opacity-100">
            {quick && (
              <Button size="sm" variant="secondary" onClick={quick.run}>
                {quick.label}
              </Button>
            )}
            {onDone && (
              <Tooltip text="Mark done">
                <button type="button" onClick={onDone} aria-label={`Mark done: ${item.title}`} className="inline-flex size-8 items-center justify-center rounded-lg border border-line-strong bg-surface text-ink-2 hover:bg-surface-2 hover:text-ink">
                  <Check className="size-4" aria-hidden />
                </button>
              </Tooltip>
            )}
          </div>
        )}
        <ConversationStatus status={item.status} />
      </div>
      {extra}
    </li>
  );
});
