/** Small helpers of the Activity page: the address, dates, durations and changes. */
import { useNavigate, useSearch } from "@tanstack/react-router";

type Navigate = (options: { search: (previous: Record<string, unknown>) => Record<string, unknown>; replace?: boolean }) => void;

/** The page's filters live in the address, so a link reopens the same view. `patch` changes several at once; digits are kept as numbers so the address reads `idays=7`, not `idays=%227%22`. */
export function useUrl(): [(key: string, fallback?: string) => string, (changes: Record<string, string>) => void] {
  const search = useSearch({ strict: false }) as Record<string, unknown>;
  const navigate = useNavigate() as unknown as Navigate;
  const get = (key: string, fallback = "") => (search[key] === undefined || search[key] === null ? fallback : String(search[key]));
  const patch = (changes: Record<string, string>) =>
    navigate({ search: (previous) => ({ ...previous, ...Object.fromEntries(Object.entries(changes).map(([k, v]) => [k, v === "" ? undefined : /^\d+$/.test(v) ? Number(v) : v])) }), replace: true });
  return [get, patch];
}

const DATE: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" };
/** "11 Dec 2026" for a date, a timestamp or a "YYYY-MM-DD" day; never a numeric 12/04/2026. */
export function dateText(value: string | Date): string {
  const d = typeof value === "string" ? new Date(value.length === 10 ? `${value}T12:00:00` : value) : value;
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString("en-GB", DATE);
}
export const weekdayDate = (d: Date): string => `${d.toLocaleDateString("en-GB", { weekday: "short" })} ${dateText(d)}`;
export const clock = (iso: string): string => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
export function utcStamp(iso: string): string {
  const d = new Date(iso);
  return `${dateText(d)}, ${d.toISOString().slice(11, 19)} UTC`;
}
export const localDayKey = (iso: string): string => {
  const d = new Date(iso);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
export const startOfDay = (d: Date): Date => new Date(d.getFullYear(), d.getMonth(), d.getDate());

/** Seconds in plain words: "22 min", "5.5 hours", "2.4 days". */
export function duration(seconds: number | null | undefined): string {
  if (seconds == null) return "Not enough data";
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))} s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  if (seconds < 86400) return `${Math.round(seconds / 360) / 10} hours`;
  return `${Math.round(seconds / 8640) / 10} days`;
}

export const zoneName = (): string => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

export const CHANNEL_WORDS: Record<string, string> = { web: "Web", mcp: "Chat app", api: "API", cli: "CLI", webhook: "Webhook", system: "System" };
export const initials = (name: string): string =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("") || "?";
