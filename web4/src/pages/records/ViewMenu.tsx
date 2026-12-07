import { useQuery } from "@tanstack/react-query";
import { Check, ChevronDown } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { cx } from "../../lib/cx";
import { useMode } from "../../mode/ModeContext";
import { buttonClass } from "../../ui/core";
import type { SearchBag } from "./data";
import { filterCounts, listQuery, viewName, viewsFor, type View } from "./query";

/**
 * "View: Hot": preset sets of filters, each with how many it shows. Choosing one replaces every
 * filter, so the number beside it is the number the list then has. Archived ones are in no view.
 */
export function ViewMenu({ search, onPick }: { search: SearchBag; onPick: (view: View) => void }) {
  const { mode } = useMode();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const views = viewsFor(mode === "job");
  const current = viewName(search, views);

  const every = listQuery({});
  const failedOnly = listQuery({ status: "failed" });
  const all = useQuery({ queryKey: ["companies", "counts", every], queryFn: () => filterCounts(every), enabled: open });
  const failed = useQuery({ queryKey: ["companies", "counts", failedOnly], queryFn: () => filterCounts(failedOnly), enabled: open });
  const countOf: Record<string, number | undefined> = {
    ready: all.data?.buckets.ready,
    hot: all.data?.hot,
    working: all.data?.buckets.working,
    failed: failed.data?.buckets.decision,
    done: all.data?.buckets.done,
    screened: all.data?.buckets.screened_out,
    all: all.data?.total,
  };

  const items = () => Array.from(root.current?.querySelectorAll<HTMLButtonElement>('[role="menuitemradio"]') ?? []);
  useEffect(() => {
    if (!open) return;
    const list = items();
    (list.find((el) => el.getAttribute("aria-checked") === "true") ?? list[0])?.focus();
    const outside = (e: PointerEvent) => !root.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  const close = () => {
    setOpen(false);
    button.current?.focus();
  };
  const onKey = (e: KeyboardEvent) => {
    if (!open) return;
    if (e.key === "Escape") {
      e.preventDefault();
      close();
    } else if (e.key === "Tab") setOpen(false);
    else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) {
      e.preventDefault();
      const list = items();
      const at = list.indexOf(document.activeElement as HTMLButtonElement);
      const next = e.key === "Home" ? 0 : e.key === "End" ? list.length - 1 : (at + (e.key === "ArrowDown" ? 1 : list.length - 1)) % list.length;
      list[next]?.focus();
    }
  };

  return (
    // Below `sm` the menu hangs from the header, not the button, so it never leaves the screen.
    <div ref={root} className="sm:relative" onKeyDown={onKey}>
      <button ref={button} type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)} className={buttonClass("secondary")}>
        View: {current}
        <ChevronDown className="size-4" aria-hidden />
      </button>
      {open && (
        <div className="absolute top-full left-0 z-20 mt-1 w-72 max-w-[calc(100vw-2rem)] overflow-hidden rounded-card border border-line bg-surface shadow-3">
          <div role="menu" aria-label="Views" className="p-1.5">
            {views.map((v) => {
              const on = v.label === current;
              return (
                <button
                  key={v.key}
                  type="button"
                  role="menuitemradio"
                  aria-checked={on}
                  tabIndex={-1}
                  onClick={() => {
                    close();
                    onPick(v);
                  }}
                  className={cx(
                    "flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-body hover:bg-surface-2 focus-visible:bg-surface-2 pointer-coarse:min-h-11",
                    on ? "bg-surface-2 font-semibold text-ink" : "text-ink-2",
                  )}
                >
                  <Check className={cx("size-4 shrink-0 text-primary", !on && "invisible")} aria-hidden />
                  <span className="flex-1">{v.label}</span>
                  <span className={cx("tnum text-body", on ? "font-semibold text-ink" : "text-muted")}>{countOf[v.key] ?? "…"}</span>
                </button>
              );
            })}
          </div>
          <p className="border-t border-line px-4 py-2.5 text-small text-muted">
            {all.isError || failed.isError ? "We couldn't count them. The views still work." : "Each view is a set of filters. The link keeps them."}
          </p>
        </div>
      )}
    </div>
  );
}
