/**
 * One model for what a list remembers. Filters live in the link (a reload or a shared link lands
 * on the same view); the sort a person picked is kept on this device, per page, and used when the
 * link names none. Pure helpers first, so they can be tested without React.
 */
import { useNavigate, useSearch } from "@tanstack/react-router";
import { useCallback, useMemo } from "react";

const PREFIX = "outbound.list.";
type Kept = Record<string, string>;

/** What this device remembers for a page; nothing when storage is refused or holds something else. */
export function readKept(page: string, storage: Pick<Storage, "getItem"> | undefined = safeStorage()): Kept {
  try {
    const raw = storage?.getItem(PREFIX + page);
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    return Object.fromEntries(Object.entries(parsed).filter(([, v]) => typeof v === "string")) as Kept;
  } catch {
    return {};
  }
}

/** Remember (or, with undefined, forget) one value for a page. */
export function keep(page: string, key: string, value: string | undefined, storage: Pick<Storage, "getItem" | "setItem"> | undefined = safeStorage()): void {
  try {
    const next = { ...readKept(page, storage) };
    if (value === undefined) delete next[key];
    else next[key] = value;
    storage?.setItem(PREFIX + page, JSON.stringify(next));
  } catch {
    // storage refused: the choice lasts for this visit only
  }
}

/** The link's value if it is allowed, else the remembered one if it is, else the fallback. */
export function choose<T extends string>(fromLink: unknown, remembered: string | undefined, allowed: readonly T[], fallback: T): T {
  const ok = (v: unknown): v is T => typeof v === "string" && (allowed as readonly string[]).includes(v);
  return ok(fromLink) ? fromLink : ok(remembered) ? remembered : fallback;
}

function safeStorage(): Storage | undefined {
  try {
    return typeof localStorage === "undefined" ? undefined : localStorage;
  } catch {
    return undefined;
  }
}

/**
 * A sort kept per page: the link wins, then what this device last chose, then the fallback.
 * `set` writes both: the choice is remembered, and the link names it unless it is the fallback.
 */
export function useKeptSort<T extends string>(page: string, key: string, allowed: readonly T[], fallback: T): [T, (value: T) => void] {
  const search = useSearch({ strict: false }) as Record<string, unknown>;
  const navigate = useNavigate();
  const remembered = useMemo(() => readKept(page)[key], [page, key, search[key]]); // eslint-disable-line react-hooks/exhaustive-deps
  const value = choose(search[key], remembered, allowed, fallback);
  const set = useCallback(
    (next: T) => {
      keep(page, key, next === fallback ? undefined : next);
      void navigate({ search: ((prev: Record<string, unknown>) => ({ ...prev, page: undefined, [key]: next === fallback ? undefined : next })) as never, replace: true });
    },
    [page, key, fallback, navigate],
  );
  return [value, set];
}

/** The filters a list keeps in its link: `read` turns the link into the filter object, `write` the other way. */
export function useLinkFilters<F extends object>(read: (search: Record<string, unknown>) => F, write: (next: F) => Record<string, unknown>): [F, (next: F) => void] {
  const search = useSearch({ strict: false }) as Record<string, unknown>;
  const navigate = useNavigate();
  const value = useMemo(() => read(search), [search]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = useCallback((next: F) => void navigate({ search: ((prev: Record<string, unknown>) => ({ ...prev, ...write(next) })) as never, replace: true }), [navigate, write]);
  return [value, set];
}
