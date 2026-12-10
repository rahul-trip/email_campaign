/** The desk's data: what happened while away, the activity feed, this week's outcomes, and the batch approval. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { useSetup } from "../../../lib/setup";
import { useSources } from "../../settings/profile/Sources";

export type Away = Schemas["AwayOut"];
export type FeedLine = Schemas["FeedOut"];
export type ReviewItem = Schemas["ReviewItemOut"];

/** When this person last had the desk open, kept in this browser only (a per-viewer convenience). The server falls back to a day. */
export function useLastSeen(): string | null {
  const key = `web4.desk.lastSeen.${useCurrent().workspace.id}`;
  const [first] = useState<string | null>(() => {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return null;
    }
  });
  useEffect(() => {
    const stamp = () => {
      try {
        window.localStorage.setItem(key, new Date().toISOString());
      } catch {
        // storage refused: the next visit counts the last day
      }
    };
    const hidden = () => document.visibilityState === "hidden" && stamp();
    document.addEventListener("visibilitychange", hidden);
    window.addEventListener("pagehide", stamp);
    return () => {
      document.removeEventListener("visibilitychange", hidden);
      window.removeEventListener("pagehide", stamp);
      stamp();
    };
  }, [key]);
  return first;
}

export function useAway(since: string | null) {
  return useQuery({
    queryKey: ["desk", "away", since],
    queryFn: () => ok(client.GET("/api/today/away", { params: { query: since ? { since } : {} } })),
    staleTime: 60_000,
  });
}

export const useFeed = (limit = 6) =>
  useQuery({
    queryKey: ["desk", "feed", limit],
    queryFn: () => ok(client.GET("/api/activity/feed", { params: { query: { limit } } })),
    refetchInterval: 30_000,
  });

export const useWeek = () =>
  useQuery({
    queryKey: ["desk", "week"],
    queryFn: () => ok(client.GET("/api/reports/outcomes", { params: { query: { days: 7 } } })),
    refetchInterval: 60_000,
  });

export type ApproveResult = { approved: number; left: { name: string; why: string }[] };

/** Approve the shown notes that pass every check. The server runs each gate again and says what it left and why. */
export function useApprovePassing(names: Record<string, string>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (ids: string[]): Promise<ApproveResult> => {
      const done = await ok(client.POST("/api/review/approve-passing", { body: { ids } }));
      return { approved: done.approved.length, left: done.skipped.map((s) => ({ name: names[s.id] ?? "A note", why: s.why })) };
    },
    onSettled: () => {
      for (const key of ["review", "status", "setup", "desk", "companies", "counts"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
}

export const SOURCE_NAMES = { resume: "Résumé", linkedin: "LinkedIn", github: "GitHub", website: "Website" } as const;
const KINDS = Object.keys(SOURCE_NAMES) as (keyof typeof SOURCE_NAMES)[];

/** How much of the profile is set up, counted from the server's own checklist: "N of M", never a percentage. */
export function useProfileSummary() {
  const setup = useSetup();
  const sources = useSources();
  const items = setup.data?.items ?? [];
  const set = items.filter((i) => i.status !== "missing").length;
  const have = new Set<string>(sources.data?.counted_kinds ?? []);
  for (const s of sources.data?.sources ?? []) have.add(s.kind);
  const missingKind = sources.data ? KINDS.find((k) => !have.has(k)) : undefined;
  return {
    ready: Boolean(setup.data),
    set,
    total: items.length,
    kinds: KINDS.map((k) => ({ kind: k, name: SOURCE_NAMES[k], has: have.has(k) })),
    haveCount: sources.data ? KINDS.filter((k) => have.has(k)).length : null,
    nudge: missingKind ? `Add ${SOURCE_NAMES[missingKind]} so I can match better` : (setup.data?.next?.title ?? null),
  };
}
