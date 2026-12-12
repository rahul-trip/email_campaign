// The installed app's plumbing: the service worker and the install prompt. No screens here.

interface InstallPrompt extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let installEvent: InstallPrompt | null = null;
let registration: ServiceWorkerRegistration | null = null;
const updateListeners = new Set<() => void>();

function announceIfWaiting() {
  if (registration?.waiting && navigator.serviceWorker.controller) updateListeners.forEach((cb) => cb());
}

/** Production builds only: registers /sw.js after the page has loaded and looks for updates. */
export function registerServiceWorker(): void {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  window.addEventListener("load", () => {
    navigator.serviceWorker
      .register("/sw.js", { scope: "/" })
      .then((reg) => {
        registration = reg;
        announceIfWaiting();
        reg.addEventListener("updatefound", () => {
          reg.installing?.addEventListener("statechange", announceIfWaiting);
        });
        const check = () => void reg.update().catch(() => undefined);
        window.setInterval(check, 60 * 60 * 1000);
        document.addEventListener("visibilitychange", () => {
          if (document.visibilityState === "visible") check();
        });
      })
      .catch(() => undefined);
  });
}

/** Calls `cb` when a new version is waiting. Returns a function that stops listening. */
export function onUpdateReady(cb: () => void): () => void {
  updateListeners.add(cb);
  announceIfWaiting();
  return () => void updateListeners.delete(cb);
}

/** Starts the waiting version and reloads once it is in charge. */
export function applyUpdate(): void {
  const waiting = registration?.waiting;
  if (!waiting) return;
  let reloaded = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (reloaded) return;
    reloaded = true;
    window.location.reload();
  });
  waiting.postMessage({ type: "skip-waiting" });
}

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

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installEvent = event as InstallPrompt;
});
window.addEventListener("appinstalled", () => {
  installEvent = null;
});

export const canInstall = (): boolean => installEvent !== null;

export async function promptInstall(): Promise<"accepted" | "dismissed" | "unavailable"> {
  if (!installEvent) return "unavailable";
  const event = installEvent;
  installEvent = null;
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
