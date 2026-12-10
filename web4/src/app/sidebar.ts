import { useCallback, useSyncExternalStore } from "react";

/** The desktop sidebar is full or an icon rail. The choice is kept in this browser, per person. */
export type SidebarState = "expanded" | "rail";

export const SIDEBAR_KEY = "outbound.web4.sidebar";

const read = (): Record<string, SidebarState> => {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(SIDEBAR_KEY) ?? "{}");
    return parsed && typeof parsed === "object" ? (parsed as Record<string, SidebarState>) : {};
  } catch {
    return {};
  }
};

// A private window cannot store: the choice then lasts the page's life, here.
let session: Record<string, SidebarState> = {};
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

const wide = () => typeof window !== "undefined" && window.matchMedia("(min-width: 1280px)").matches;

/** Where nothing was chosen yet: full from 1280px up, the rail between 1024 and 1279. */
const fallback = (): SidebarState => (wide() ? "expanded" : "rail");

const pick = (user: string): SidebarState => {
  const stored = read()[user] ?? session[user];
  return stored === "expanded" || stored === "rail" ? stored : fallback();
};

function subscribe(onChange: () => void) {
  listeners.add(onChange);
  const onStorage = (e: StorageEvent) => e.key === SIDEBAR_KEY && onChange();
  window.addEventListener("storage", onStorage);
  window.addEventListener("resize", onChange);
  return () => {
    listeners.delete(onChange);
    window.removeEventListener("storage", onStorage);
    window.removeEventListener("resize", onChange);
  };
}

/** The sidebar's state for a person, and a way to change it. Writes only on a choice, never for the default. */
export function useSidebar(user: string) {
  const state = useSyncExternalStore(subscribe, () => pick(user), () => "expanded" as SidebarState);
  const set = useCallback(
    (next: SidebarState) => {
      session = { ...session, [user]: next };
      try {
        localStorage.setItem(SIDEBAR_KEY, JSON.stringify({ ...read(), [user]: next }));
      } catch {
        /* private window: the choice lasts until the page is closed */
      }
      emit();
    },
    [user],
  );
  const toggle = useCallback(() => set(pick(user) === "rail" ? "expanded" : "rail"), [set, user]);
  return { state, collapsed: state === "rail", toggle, set };
}
