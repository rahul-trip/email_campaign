import { client, type Schemas } from "../api/client";

/**
 * What feedback carries without the person typing it: the page's path (never its query string,
 * which can hold anything), the browser family, the window size, and the last few API calls that
 * failed, as their request id and status only (never a body). The app has no build stamp, so no
 * app version is sent.
 */
export type FeedbackContext = Schemas["FeedbackContextIn"];
type Failed = { request_id: string; status: number };

const KEEP = 10;
const failed: Failed[] = [];

/** Remember a failed answer: the newest ten, oldest dropped first. */
export function rememberFailure(status: number, requestId: string | null) {
  failed.push({ request_id: (requestId ?? "").slice(0, 64), status });
  if (failed.length > KEEP) failed.splice(0, failed.length - KEEP);
}

export const recentFailures = (): Failed[] => failed.slice();

// Every answer the generated client gets passes here; the server stamps each with X-Request-ID.
// Feedback's own refusals are left out: they say nothing about the page the person is on.
client.use({
  onResponse({ response, request }) {
    if (response.ok || new URL(request.url).pathname === "/api/feedback") return undefined;
    rememberFailure(response.status, response.headers.get("X-Request-ID"));
    return undefined;
  },
});

/** The browser's family from its user agent ("Chrome 132", "Safari 18", "Firefox 133"), never the whole string. */
export function browserFamily(ua: string): string {
  const pick = (name: string, re: RegExp) => {
    const m = ua.match(re);
    return m ? `${name} ${m[1]}` : null;
  };
  return (
    pick("Edge", /Edg\/(\d+)/) ??
    pick("Opera", /OPR\/(\d+)/) ??
    pick("Firefox", /Firefox\/(\d+)/) ??
    pick("Chrome", /Chrome\/(\d+)/) ??
    pick("Safari", /Version\/(\d+)[.\d]* .*Safari/) ??
    "Other"
  );
}

export function collectContext(): FeedbackContext {
  return {
    browser: browserFamily(navigator.userAgent),
    viewport: `${window.innerWidth}x${window.innerHeight}`,
    errors: recentFailures(),
  };
}

/** The page's address without its query string or hash. */
export const pagePath = () => window.location.pathname.slice(0, 500);
