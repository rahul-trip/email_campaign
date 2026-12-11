/**
 * The suggestions to connect a chat app (Claude, ChatGPT, Gemini) that appear around the app: who
 * sees them, when they go, the "New" labels, and the click count for the staff's Activity page.
 *
 * Every suggestion is for workspace admins only (only they can connect an app), only while the
 * server offers chat apps, and only until the workspace has a connected app or a token. All of
 * them read the one `["mcp"]` query that Settings → Chat apps reads, so none adds a request.
 */
import { useQuery } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { client, ok, type Schemas } from "../api/client";
import { isViewing, useCurrent } from "../app/session";

/** The "New" labels show until this day (14 days after they shipped), or until the person opens Chat apps. */
export const CHAT_APPS_NEW_UNTIL = "2026-12-25";

export type NudgeSource = Schemas["NudgeClickIn"]["source"];

/** Each dismissal is kept in this browser under its own key. */
export const DESK_CARD_KEY = "outbound.chat-apps-nudge";
export const NETWORK_HINT_KEY = "outbound.chat-apps-network-hint";
export const CHAT_TAB_SEEN_KEY = "outbound.chat-apps-tab-seen";

// Flags set while storage is refused still hold for this visit.
const memory = new Set<string>();
const listeners = new Set<() => void>();

const stored = (key: string): boolean => {
  if (memory.has(key)) return true;
  try {
    return localStorage.getItem(key) === "1";
  } catch {
    return false;
  }
};

/** Set a flag for good in this browser, and tell every component that reads it. */
export function setFlag(key: string): void {
  memory.add(key);
  try {
    localStorage.setItem(key, "1");
  } catch {
    // storage refused: the flag holds for this visit only
  }
  for (const listener of listeners) listener();
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const useFlag = (key: string): boolean => useSyncExternalStore(subscribe, () => stored(key));

/** A workspace admin acting as themselves (never staff looking in). */
export function useChatAppsAdmin(): boolean {
  const { workspace } = useCurrent();
  return workspace.role === "admin" && !isViewing(workspace);
}

/** The workspace's chat apps and tokens: the query Settings → Chat apps shares, read at most every few minutes from here. */
const useMcp = (enabled: boolean) => useQuery({ queryKey: ["mcp"], queryFn: () => ok(client.GET("/api/integrations/mcp")), enabled, staleTime: 5 * 60_000 });

/** Whether a suggestion is worth showing: the server offers chat apps and none is connected yet. */
const open = (data: Schemas["McpOut"] | undefined): boolean => Boolean(data && data.enabled && data.apps.length === 0 && data.tokens.length === 0);

/** A suggestion that is not dismissed (the last onboarding step): admins, until an app is connected. */
export function useChatAppsOpen(): boolean {
  const admin = useChatAppsAdmin();
  const mcp = useMcp(admin);
  return admin && open(mcp.data);
}

/** One dismissible suggestion: shown to admins until dismissed (under `key`) or an app is connected. */
export function useChatAppsNudge(key: string): { show: boolean; dismiss: () => void } {
  const admin = useChatAppsAdmin();
  const dismissed = useFlag(key);
  const mcp = useMcp(admin && !dismissed);
  return { show: admin && !dismissed && open(mcp.data), dismiss: () => setFlag(key) };
}

/** The "New" label beside Chat apps: until the fixed day, until the person opens the tab, and until an app is connected. */
export function useChatAppsNew(): boolean {
  const admin = useChatAppsAdmin();
  const seen = useFlag(CHAT_TAB_SEEN_KEY);
  const due = Date.now() < Date.parse(`${CHAT_APPS_NEW_UNTIL}T00:00:00Z`);
  const mcp = useMcp(admin && due && !seen);
  return admin && due && !seen && open(mcp.data);
}

/** Count a click on a suggestion. Fire and forget: it never waits, and a failure is ignored. */
export function recordNudge(source: NudgeSource): void {
  try {
    void client.POST("/api/activity/nudge", { body: { source } }).catch(() => undefined);
  } catch {
    // counting a click must never get in the way of the click
  }
}
