import { useNavigate, useSearch } from "@tanstack/react-router";

/** One value kept in the address (a search param), so a reload or a shared link lands on the same view. */
export function useUrlParam<T extends string>(key: string, fallback: T, allowed: readonly T[]): [T, (value: T) => void] {
  const search = useSearch({ strict: false }) as Record<string, unknown>;
  const navigate = useNavigate();
  const raw = search[key];
  const value = (allowed as readonly string[]).includes(raw as string) ? (raw as T) : fallback;
  const set = (next: T) => void navigate({ search: ((prev: Record<string, unknown>) => ({ ...prev, [key]: next === fallback ? undefined : next })) as never, replace: true });
  return [value, set];
}
