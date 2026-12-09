import { SlidersHorizontal } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { cx } from "../lib/cx";
import { Button } from "./core";
import { ChipToggle } from "./form";

export type FilterGroup = {
  key: string;
  label: string;
  options: readonly { value: string; label: string }[];
};

/** A scrolling row of quick filters: one line on a phone, swiped sideways, never wrapping the page. */
export function QuickChips({
  label,
  children,
  className,
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className={cx(
        "-mx-1 flex items-center gap-2 overflow-x-auto px-1 pb-1 [scrollbar-width:none]",
        className,
      )}
    >
      {children}
    </div>
  );
}

/**
 * A "Filters" button with a count of what is on. It opens a small panel of groups (one choice
 * each, tap again to take it off) and applies them together; "Clear" takes every group off.
 * The values live in the caller's link, so a reload keeps them.
 */
export function FilterMenu({
  groups,
  values,
  onApply,
}: {
  groups: readonly FilterGroup[];
  values: Record<string, string | undefined>;
  onApply: (next: Record<string, string | undefined>) => void;
}) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(values);
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const on = groups.filter((g) => values[g.key]).length;
  useEffect(() => {
    if (open) setDraft(values);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) =>
      !box.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  const finish = (next: Record<string, string | undefined>) => {
    onApply(next);
    setOpen(false);
  };
  return (
    <div ref={box} className="relative">
      <Button
        variant="secondary"
        size="sm"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        <SlidersHorizontal className="size-4" aria-hidden /> Filters
        {on > 0 && (
          <span className="tnum rounded-full bg-primary px-1.5 text-label font-semibold text-primary-ink">
            {on}
          </span>
        )}
      </Button>
      {open && (
        <div
          id={id}
          role="dialog"
          aria-label="Filters"
          className="absolute right-0 z-20 mt-2 w-[min(22rem,calc(100vw-2rem))] space-y-4 rounded-card border border-line bg-surface p-4 shadow-lg"
        >
          {groups.map((g) => (
            <fieldset key={g.key}>
              <legend className="mb-1.5 text-label font-semibold text-muted">
                {g.label}
              </legend>
              <div className="flex flex-wrap gap-2">
                {g.options.map((o) => (
                  <ChipToggle
                    key={o.value}
                    picked={draft[g.key] === o.value}
                    onToggle={() =>
                      setDraft({
                        ...draft,
                        [g.key]: draft[g.key] === o.value ? undefined : o.value,
                      })
                    }
                  >
                    {o.label}
                  </ChipToggle>
                ))}
              </div>
            </fieldset>
          ))}
          <div className="flex justify-between gap-2">
            <Button
              variant="tertiary"
              size="sm"
              onClick={() =>
                finish(
                  Object.fromEntries(groups.map((g) => [g.key, undefined])),
                )
              }
            >
              Clear
            </Button>
            <Button variant="primary" size="sm" onClick={() => finish(draft)}>
              Apply
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
