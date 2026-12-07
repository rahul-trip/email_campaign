// [hydrogen] First-touch marketing attribution stored in sessionStorage across public/landing navigation.

const ATTRIBUTION_KEY = "outbound.attribution";

const UTM_PARAMS = [
  "utm_source",
  "utm_medium",
  "utm_campaign",
  "utm_term",
  "utm_content",
] as const;

// [hydrogen] Marketing attribution payload attached to signup/onboarding requests.
export type Attribution = {
  utm_source?: string;
  utm_medium?: string;
  utm_campaign?: string;
  utm_term?: string;
  utm_content?: string;
  referrer?: string;
  landing_path?: string;
  intent?: "job" | "customer";
};

function readRawAttribution(): Attribution {
  try {
    const raw = sessionStorage.getItem(ATTRIBUTION_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    return parsed as Attribution;
  } catch {
    return {};
  }
}

function externalReferrer(): string | undefined {
  const ref = document.referrer;
  if (!ref) return undefined;
  try {
    const url = new URL(ref);
    if (url.host && url.host !== window.location.host) return ref;
  } catch {
    // ignore malformed referrer
  }
  return undefined;
}

// [hydrogen] Capture first-touch attribution from URL params, landing path, and external referrer.
export function captureAttribution(): void {
  try {
    const existing = readRawAttribution();
    const next: Attribution = { ...existing };

    if (!next.landing_path && window.location.pathname) {
      next.landing_path = window.location.pathname;
    }

    if (!next.referrer) {
      const ref = externalReferrer();
      if (ref) next.referrer = ref;
    }

    const params = new URLSearchParams(window.location.search);
    for (const key of UTM_PARAMS) {
      const value = params.get(key)?.trim();
      if (value) next[key] = value;
    }

    const intent = params.get("intent");
    if (intent === "job" || intent === "customer") {
      next.intent = intent;
    }

    if (Object.keys(next).length > 0) {
      sessionStorage.setItem(ATTRIBUTION_KEY, JSON.stringify(next));
    }
  } catch {
    // storage blocked
  }
}

// [hydrogen] Return stored attribution if non-empty, else undefined.
export function readAttribution(): Attribution | undefined {
  const stored = readRawAttribution();
  return Object.keys(stored).length > 0 ? stored : undefined;
}

// [hydrogen] Clear stored attribution from sessionStorage.
export function clearAttribution(): void {
  try {
    sessionStorage.removeItem(ATTRIBUTION_KEY);
  } catch {
    // storage blocked
  }
}
