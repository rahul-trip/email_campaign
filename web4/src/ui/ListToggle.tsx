import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useCallback, useRef, useState } from "react";
import { keep, readKept } from "../lib/listState";
import { buttonClass } from "./core";
import { Tooltip } from "./Tooltip";

/**
 * Whether a page's left list is shown beside the open item, kept on this device per page (the same
 * store as the kept sort). Hiding it gives the reader the full width. `focusRef` goes on both
 * toggle buttons: the one that appears takes the focus from the one that was pressed.
 */
export function useListShown(page: string) {
  const [shown, setShown] = useState(() => readKept(page).list !== "hidden");
  const moved = useRef(false);
  const toggle = useCallback(() => {
    moved.current = true;
    setShown((was) => {
      keep(page, "list", was ? "hidden" : undefined);
      return !was;
    });
  }, [page]);
  const focusRef = useCallback((el: HTMLButtonElement | null) => {
    if (el && moved.current) {
      moved.current = false;
      el.focus();
    }
  }, []);
  return { shown, toggle, focusRef };
}

/** The icon button that hides or shows the list. `noun` names what the list holds. */
export function ListToggle({ shown, onToggle, noun, controls, focusRef }: { shown: boolean; onToggle: () => void; noun: string; controls?: string; focusRef?: (el: HTMLButtonElement | null) => void }) {
  const label = shown ? `Hide the list of ${noun}` : `Show the list of ${noun}`;
  const Icon = shown ? PanelLeftClose : PanelLeftOpen;
  return (
    <Tooltip text={shown ? "Hide the list for a wider view" : "Show the list again"}>
      <button ref={focusRef} type="button" aria-label={label} aria-expanded={shown} aria-controls={shown ? controls : undefined} onClick={onToggle} className={buttonClass("tertiary", "sm", "!px-2")} data-testid="list-toggle">
        <Icon className="size-4" aria-hidden />
      </button>
    </Tooltip>
  );
}

/** The narrow rail a hidden list leaves: the button that brings it back, and how many it holds. */
export function ListRail({ count, children }: { count: number; children: React.ReactNode }) {
  return (
    <div className="sticky top-4 flex flex-col items-center gap-1 rounded-card border border-line bg-surface py-2">
      {children}
      <span className="tnum text-label text-muted" aria-hidden>
        {count}
      </span>
    </div>
  );
}
