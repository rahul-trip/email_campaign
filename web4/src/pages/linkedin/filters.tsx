import { useNavigate, useSearch } from "@tanstack/react-router";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "../../ui/core";
import { useToast } from "../../ui/overlay";

/**
 * The LinkedIn page's filters: a search box and counted pills, every one kept in the link (so a
 * reload or a shared link lands on the same list), and one "Reset filters" with an undo.
 */
export type Bag = Record<string, unknown>;
export const str = (v: unknown): string | undefined => (typeof v === "string" && v ? v : undefined);
export const flag = (v: unknown): boolean => v === true || v === "true";
export const SCORE_MIN = 70;

/** The page's search params and a way to change some of them (undefined takes one away) without moving the page. */
export function useUrlState() {
  const search = useSearch({ strict: false }) as Bag;
  const navigate = useNavigate();
  const set = (change: Bag) => void navigate({ to: ".", search: ((prev: Bag) => ({ ...prev, ...change })) as never, replace: true, resetScroll: false });
  return { search, set, navigate };
}

/** A search box that writes `q` to the link a moment after typing stops. */
export function SearchField({ label, placeholder, phone = false }: { label: string; placeholder: string; phone?: boolean }) {
  const { search, set } = useUrlState();
  const current = str(search.q) ?? "";
  const [typed, setTyped] = useState(current);
  useEffect(() => setTyped(current), [current]);
  useEffect(() => {
    if (typed.trim() === current) return;
    const timer = window.setTimeout(() => set({ q: typed.trim() || undefined }), 300);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typed]);
  return (
    <div className={phone ? "relative min-w-0 flex-1" : "relative min-w-56 flex-1 sm:max-w-sm"}>
      <Search className={phone ? "pointer-events-none absolute top-3.5 left-3 size-4 text-faint" : "pointer-events-none absolute top-3 left-3 size-4 text-faint"} aria-hidden />
      <input
        aria-label={label}
        value={typed}
        onChange={(e) => setTyped(e.target.value)}
        placeholder={placeholder}
        className={phone ? "min-h-11 w-full rounded-control border border-line-strong bg-surface pr-3 pl-9 text-body text-ink placeholder:text-faint focus-visible:border-primary" : "min-h-10 w-full rounded-control border border-line-strong bg-surface pr-3 pl-9 text-body text-ink placeholder:text-faint hover:border-ink-2 focus-visible:border-primary pointer-coarse:min-h-11"}
      />
    </div>
  );
}

/** Takes every filter away at once; "Undo" in the toast puts them back. `keep` names params that are not filters. */
export function ResetFilters({ keep = [] }: { keep?: string[] }) {
  const { search, navigate } = useUrlState();
  const toast = useToast();
  return (
    <Button
      variant="tertiary"
      size="sm"
            onClick={() => {
        const before = search;
        const kept = Object.fromEntries(keep.filter((k) => search[k] !== undefined).map((k) => [k, search[k]]));
        void navigate({ to: ".", search: kept as never, replace: true });
        toast({ message: "Filters reset", undo: () => void navigate({ to: ".", search: before as never, replace: true }) });
      }}
    >
      Reset filters
    </Button>
  );
}
