/**
 * The phone's list controls: one row (search, Filters, Sort), one scrollable row of status pills,
 * one row of the filters that are on, and the bottom sheets they open. Pages use these below the
 * `sm` breakpoint only (`usePhone`); desktop keeps its own controls.
 */
import { ArrowDownUp, Check, SlidersHorizontal, X } from "lucide-react";
import {
  useEffect,
  useId,
  useRef,
  type HTMLAttributes,
  type ReactNode,
} from "react";
import { cx } from "../lib/cx";
import { Button } from "./core";

/** Pills and chips share one height (32px), with a 44px touch area on a touch screen. */
const PILL =
  "inline-flex min-h-8 shrink-0 items-center gap-1.5 rounded-full border px-3 text-small font-medium whitespace-nowrap transition-colors duration-150 before:absolute before:inset-x-0 before:-inset-y-1.5 before:content-[''] relative";

/** A horizontally scrolling row with a fade where more is hidden. The 16px page gutter is kept at both ends. */
function ScrollRow({
  children,
  ...rest
}: { children: ReactNode } & HTMLAttributes<HTMLDivElement>) {
  return (
    <div className="relative -mx-4">
      <div
        {...rest}
        className="flex items-center gap-2 overflow-x-auto px-4 py-1.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {children}
        <span aria-hidden className="w-2 shrink-0" />
      </div>
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-bg to-transparent"
      />
    </div>
  );
}

export type PhoneTab<T extends string> = {
  value: T;
  label: string;
  count?: number;
};

/** Status tabs as one scrollable row of pills. A tab with no records is hidden unless it is in `always` or is the chosen one. */
export function ScrollTabs<T extends string>({
  tabs,
  value,
  onChange,
  label,
  always = [],
}: {
  tabs: readonly PhoneTab<T>[];
  value: T;
  onChange: (v: T) => void;
  label: string;
  always?: readonly T[];
}) {
  const shown = tabs.filter(
    (t) =>
      t.value === value ||
      always.includes(t.value) ||
      t.count === undefined ||
      t.count > 0,
  );
  const chosen = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    chosen.current?.scrollIntoView?.({ block: "nearest", inline: "center" });
  }, [value]);
  return (
    <ScrollRow role="tablist" aria-label={label}>
      {shown.map((t) => {
        const on = t.value === value;
        return (
          <button
            key={t.value}
            ref={on ? chosen : undefined}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onChange(t.value)}
            className={cx(
              PILL,
              on
                ? "border-primary bg-primary text-primary-ink"
                : "border-transparent bg-surface-2 text-ink-2",
            )}
          >
            {t.label}
            {t.count !== undefined && (
              <span className="tnum font-semibold">{t.count}</span>
            )}
          </button>
        );
      })}
    </ScrollRow>
  );
}

/** Removable chips for the filters that are on. Nothing at all when none is. */
export function ActiveChips({
  chips,
}: {
  chips: readonly { key: string; label: string; onRemove: () => void }[];
}) {
  if (!chips.length) return null;
  return (
    <ScrollRow role="group" aria-label="Filters on">
      {chips.map((c) => (
        <button
          key={c.key}
          type="button"
          onClick={c.onRemove}
          aria-label={`Remove filter ${c.label}`}
          className={cx(
            PILL,
            "border-primary bg-primary-soft text-primary-on-soft",
          )}
        >
          {c.label}
          <X className="size-4" aria-hidden />
        </button>
      ))}
    </ScrollRow>
  );
}

const ICON_BUTTON =
  "relative inline-flex size-11 shrink-0 items-center justify-center rounded-control border border-line-strong bg-surface text-ink hover:bg-surface-2";

/** Search that grows, then the Filters button (with how many are on) and the Sort button. */
export function PhoneControls({
  search,
  onFilters,
  onSort,
  filterCount,
  sortLabel,
}: {
  search: ReactNode;
  onFilters: () => void;
  onSort?: () => void;
  filterCount: number;
  sortLabel?: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <div className="min-w-0 flex-1">{search}</div>
      <button
        type="button"
        onClick={onFilters}
        aria-haspopup="dialog"
        aria-label={filterCount ? `Filters, ${filterCount} on` : "Filters"}
        className={ICON_BUTTON}
      >
        <SlidersHorizontal className="size-5" aria-hidden />
        {filterCount > 0 && (
          <span
            aria-hidden
            className="tnum absolute -top-1.5 -right-1.5 inline-flex min-w-5 items-center justify-center rounded-full bg-primary px-1 text-label font-semibold text-primary-ink"
          >
            {filterCount}
          </span>
        )}
      </button>
      {onSort && (
        <button
          type="button"
          onClick={onSort}
          aria-haspopup="dialog"
          aria-label={`Sort: ${sortLabel}`}
          className={ICON_BUTTON}
        >
          <ArrowDownUp className="size-5" aria-hidden />
        </button>
      )}
    </div>
  );
}

/**
 * A bottom sheet on the native dialog: the browser traps focus, Escape closes it and focus goes back
 * to the button that opened it. The page behind does not scroll while it is open.
 */
export function Sheet({
  open,
  title,
  onClose,
  children,
  footer,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
    if (!open) return;
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = before;
    };
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => {
        // The browser lets Tab leave a modal dialog for its own toolbar: keep it inside.
        if (e.key !== "Tab") return;
        const inside = [...e.currentTarget.querySelectorAll<HTMLElement>("button:not([disabled]), select, input, [href], [tabindex]:not([tabindex='-1'])")].filter((el) => el.offsetParent !== null);
        const [first, last] = [inside[0], inside[inside.length - 1]];
        if (!first || !last) return;
        const now = document.activeElement;
        if (e.shiftKey && now === first) (e.preventDefault(), last.focus());
        else if (!e.shiftKey && now === last) (e.preventDefault(), first.focus());
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 max-h-[85dvh] w-full max-w-full flex-col overflow-hidden rounded-t-card border border-b-0 border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim open:flex"
    >
      <div
        aria-hidden
        className="mx-auto mt-2 h-1 w-10 shrink-0 rounded-full bg-line-strong"
      />
      <div className="flex shrink-0 items-center justify-between border-b border-line px-4 pt-1 pb-2">
        <h2 id={titleId} className="text-heading font-semibold">
          {title}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={`Close ${title.toLowerCase()}`}
          className="inline-flex size-11 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2"
        >
          <X className="size-5" aria-hidden />
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4">
        {children}
      </div>
      {footer && (
        <div className="flex shrink-0 gap-2 border-t border-line bg-surface px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          {footer}
        </div>
      )}
    </dialog>
  );
}

/** A row with a switch at its right: 48px high, the whole row is the button. */
export function SwitchRow({
  label,
  on,
  onChange,
  disabled,
}: {
  label: string;
  on: boolean;
  onChange: (on: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      disabled={disabled}
      onClick={() => onChange(!on)}
      className="flex min-h-12 w-full items-center justify-between border-b border-line text-body text-ink last:border-b-0 disabled:opacity-50"
    >
      {label}
      <span
        aria-hidden
        className={cx(
          "relative inline-flex h-6 w-10 shrink-0 items-center rounded-full border transition-colors",
          on ? "border-primary bg-primary" : "border-line-strong bg-surface-3",
        )}
      >
        <span
          className={cx(
            "size-4 rounded-full bg-surface shadow-1 transition-transform",
            on ? "translate-x-5" : "translate-x-1",
          )}
        />
      </span>
    </button>
  );
}

/** Choices side by side in one row, one chosen: the Fit row. */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex gap-2">
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.value)}
            className={cx(
              "min-h-11 min-w-0 flex-1 rounded-full border px-1 text-small font-semibold",
              on
                ? "border-primary bg-primary text-primary-ink"
                : "border-transparent bg-surface-2 text-ink-2",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/** A native select drawn as "Name  Value": the phone's own picker opens, and nothing is custom. */
export function SheetSelect({
  name,
  on,
  value,
  onChange,
  children,
}: {
  name: string;
  on?: string;
  value: string;
  onChange: (value: string | undefined) => void;
  children: ReactNode;
}) {
  return (
    <span
      className={cx(
        "relative flex min-h-11 min-w-0 items-center justify-between gap-2 rounded-control border px-3 text-body has-[select:focus-visible]:outline-2 has-[select:focus-visible]:outline-offset-2 has-[select:focus-visible]:outline-primary",
        on
          ? "border-primary bg-primary-soft text-primary-on-soft"
          : "border-line-strong bg-surface text-ink",
      )}
    >
      <span aria-hidden className="shrink-0">
        {name}
      </span>
      <span aria-hidden className="truncate text-small text-muted">
        {on ?? "Any"}
      </span>
      <select
        aria-label={name}
        value={value}
        onChange={(e) => onChange(e.target.value || undefined)}
        className="absolute inset-0 size-full cursor-pointer appearance-none rounded-control bg-surface text-ink opacity-0"
      >
        <option value="">Any</option>
        {children}
      </select>
    </span>
  );
}

/** A sort key; `first` and `second` name its two directions, or are left out when the key has one order. */
export type SortChoice = { value: string; label: string; first?: string; second?: string };

/** The sort keys as a radio list with arrow keys, then the direction in words that are true for that key. */
export function SortSheet({
  open,
  onClose,
  keys,
  sort,
  direction,
  onSort,
  onDirection,
}: {
  open: boolean;
  onClose: () => void;
  keys: readonly SortChoice[];
  sort: string;
  direction?: "first" | "second";
  onSort: (key: string) => void;
  onDirection?: (d: "first" | "second") => void;
}) {
  const current = keys.find((k) => k.value === sort) ?? keys[0];
  return (
    <Sheet
      open={open}
      title="Sort"
      onClose={onClose}
      footer={
        <Button variant="primary" className="w-full" onClick={onClose}>
          Done
        </Button>
      }
    >
      <div
        role="radiogroup"
        aria-label="Sort by"
        onKeyDown={(e) => {
          const i = keys.findIndex((k) => k.value === current.value);
          const step =
            e.key === "ArrowDown" || e.key === "ArrowRight"
              ? 1
              : e.key === "ArrowUp" || e.key === "ArrowLeft"
                ? -1
                : 0;
          if (!step) return;
          e.preventDefault();
          const next = keys[(i + step + keys.length) % keys.length];
          onSort(next.value);
          (
            e.currentTarget.querySelector(
              `[data-key="${next.value}"]`,
            ) as HTMLElement | null
          )?.focus();
        }}
      >
        {keys.map((k) => {
          const on = k.value === current.value;
          return (
            <button
              key={k.value}
              type="button"
              role="radio"
              aria-checked={on}
              tabIndex={on ? 0 : -1}
              data-key={k.value}
              onClick={() => onSort(k.value)}
              className="flex min-h-12 w-full items-center justify-between border-b border-line text-body text-ink last:border-b-0"
            >
              {k.label}
              {on && <Check className="size-5 text-primary" aria-hidden />}
            </button>
          );
        })}
      </div>
      {current.first && current.second && onDirection && (
      <div
        role="radiogroup"
        aria-label="Order"
        className="mt-4 flex rounded-full bg-surface-2 p-1"
      >
        {(["first", "second"] as const).map((d) => {
          const on = direction === d;
          return (
            <button
              key={d}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => onDirection(d)}
              className={cx(
                "min-h-11 min-w-0 flex-1 rounded-full px-2 text-small font-semibold",
                on ? "bg-primary text-primary-ink" : "text-ink-2",
              )}
            >
              {d === "first" ? current.first : current.second}
            </button>
          );
        })}
      </div>
      )}
    </Sheet>
  );
}
