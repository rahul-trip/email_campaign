// The installed app's plumbing: the service worker and the install prompt. The one screen that
// uses it is the install panel in Settings → Name & look (pages/settings/InstallApp.tsx).

interface InstallPrompt extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let installEvent: InstallPrompt | null = null;

// Updates need no one (decision 120): a new version takes over as soon as it is installed, and the
// page reloads into it only while nobody is looking at it (the tab is in the background or the
// phone is locked), so it never interrupts typing. Typed text is kept as drafts anyway.
let outdated = false;

function reloadWhenHidden() {
  outdated = true;
  if (document.visibilityState === "hidden") window.location.reload();
}

/** Production builds only: registers /sw.js after the page has loaded and looks for updates. */
export function registerServiceWorker(): void {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  // The first worker taking charge of a new visitor is not an update.
  const hadController = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (hadController) reloadWhenHidden();
  });
  document.addEventListener("visibilitychange", () => {
    if (outdated && document.visibilityState === "hidden") window.location.reload();
  });
  window.addEventListener("load", () => {
    navigator.serviceWorker
      .register("/sw.js", { scope: "/" })
      .then((reg: ServiceWorkerRegistration | undefined) => {
        // Some browsers (and blocked test browsers) resolve without a registration.
        if (!reg) return;
        const check = () => void reg.update().catch(() => undefined);
        window.setInterval(check, 60 * 60 * 1000);
        document.addEventListener("visibilitychange", () => {
          if (document.visibilityState === "visible") check();
        });
      })
      .catch(() => undefined);
  });
}

// After a deploy an open page may ask for a page's code that the server no longer has: load the new
// version instead of showing a broken page. Once per minute at most, so a real outage cannot loop.
window.addEventListener("vite:preloadError", (event) => {
  const key = "outbound-reloaded-at";
  const last = Number(sessionStorage.getItem(key) ?? 0);
  if (Date.now() - last < 60_000) return;
  event.preventDefault();
  sessionStorage.setItem(key, String(Date.now()));
  window.location.reload();
});

/** Empties the app's caches (on sign-out). Never throws. */
export async function clearCaches(): Promise<void> {
  try {
    const worker = (await navigator.serviceWorker?.getRegistration())?.active;
    worker?.postMessage({ type: "clear" });
    if (typeof caches !== "undefined") {
      const names = await caches.keys();
      await Promise.all(names.filter((n) => n.startsWith("outbound-")).map((n) => caches.delete(n)));
    }
  } catch {
    // nothing to clear
  }
}

// Who wants to know when the browser starts or stops offering to install (Settings → Name & look).
const listeners = new Set<() => void>();
let installedHere = false;
const changed = () => listeners.forEach((fn) => fn());

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installEvent = event as InstallPrompt;
  changed();
});
window.addEventListener("appinstalled", () => {
  installEvent = null;
  installedHere = true;
  changed();
});

export const canInstall = (): boolean => installEvent !== null;

/** The app was installed from this page just now (the page itself is still a browser tab). */
export const justInstalled = (): boolean => installedHere;

/** Calls `fn` whenever canInstall() or justInstalled() may have changed; returns the unsubscribe. */
export function onInstallChange(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export async function promptInstall(): Promise<"accepted" | "dismissed" | "unavailable"> {
  if (!installEvent) return "unavailable";
  const event = installEvent;
  installEvent = null;
  changed();
  await event.prompt();
  return (await event.userChoice).outcome;
}

export function isStandalone(): boolean {
  const nav = navigator as Navigator & { standalone?: boolean };
  return window.matchMedia("(display-mode: standalone)").matches || nav.standalone === true;
}

export function isIos(): boolean {
  return /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}
