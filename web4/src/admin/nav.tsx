/** Links and URL state inside the console. The console has its own router (basepath /admin), so
 * these are the router's components with the route names loosened to strings. */
import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import type { ReactNode } from "react";

type LinkProps = {
  to: string;
  params?: Record<string, string>;
  className?: string;
  children?: ReactNode;
  activeOptions?: { exact?: boolean };
  activeProps?: { className?: string };
  title?: string;
  "aria-label"?: string;
};

export const A = Link as unknown as (props: LinkProps) => React.JSX.Element;
export const useGo = () => useNavigate() as unknown as (options: { to: string; params?: Record<string, string> }) => Promise<void>;
export const useRouteId = () => (useParams({ strict: false }) as { id?: string }).id ?? "";

type Navigate = (options: { search: (previous: Record<string, unknown>) => Record<string, unknown>; replace?: boolean }) => void;

/**
 * One value that lives in the address (`?tab=activity`), so a reload and a shared link land on the
 * same tab or filter. A value equal to its default is left out of the address.
 */
export function useParam(key: string, fallback = ""): [string, (value: string) => void] {
  const search = useSearch({ strict: false }) as Record<string, unknown>;
  const navigate = useNavigate() as unknown as Navigate;
  const raw = search[key];
  const value = raw === undefined || raw === null ? fallback : String(raw);
  const set = (next: string) => navigate({ search: (previous) => ({ ...previous, [key]: next && next !== fallback ? next : undefined }), replace: true });
  return [value, set];
}
