import { useSyncExternalStore } from "react";

/** A phone: narrower than Tailwind's `sm` (640px). Tablets and desktops keep the full controls. */
const QUERY = "(max-width: 639.98px)";

const subscribe = (notify: () => void) => {
  const media = window.matchMedia(QUERY);
  media.addEventListener("change", notify);
  return () => media.removeEventListener("change", notify);
};

export const usePhone = (): boolean => useSyncExternalStore(subscribe, () => window.matchMedia(QUERY).matches, () => false);
