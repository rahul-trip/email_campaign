import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../api/client";

/** The plan, the credits left and whether the engine may work. Read again every minute. */
export const useUsage = () => useQuery({ queryKey: ["usage"], queryFn: () => ok(client.GET("/api/usage")), refetchInterval: 60_000 });

/** The addresses still being checked: counted in Needs you (below) and listed by Today's card, in one request. */
export const checkingQuery = {
  queryKey: ["companies", "needs", "checking"],
  queryFn: () => ok(client.GET("/api/companies", { params: { query: { status: "held", hold_reason: "catch_all_resolving", limit: 3 } } })),
  refetchInterval: 20_000,
  refetchIntervalInBackground: false,
} as const;

/**
 * What a person can act on right now: drafts to approve, and what Needs you holds: companies that need a
 * decision, added websites to confirm, and work waiting for credits (leads and added rows).
 */
export function useCounts() {
  const status = useQuery({
    queryKey: ["status"],
    queryFn: () => ok(client.GET("/api/status")),
    refetchInterval: 20_000,
    refetchIntervalInBackground: false,
  });
  const usage = useUsage();
  const sites = useQuery({ queryKey: ["waiting"], queryFn: () => ok(client.GET("/api/targets/waiting")), refetchInterval: 60_000 });
  // Counted as Needs you counts its tabs (pages/NeedsYou.tsx): addresses being checked are on its Held tab,
  // and the leads waiting for credits are the ones it lists.
  const total = (query: Record<string, string | boolean>) => ({
    queryKey: ["companies", "needs", "count", query],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { ...query, limit: 1 } } })).then((p) => p.total),
    refetchInterval: 20_000,
    refetchIntervalInBackground: false,
  });
  const checking = useQuery({ ...checkingQuery, select: (p) => p.total });
  const parked = useQuery(total({ waiting_for_credits: true }));
  const credits = (parked.data ?? 0) + (usage.data?.waiting_rows ?? 0);
  const decision = (status.data?.buckets?.decision ?? 0) + (checking.data ?? 0);
  const websites = sites.data?.length ?? 0;
  return {
    status,
    review: status.data?.waiting_for_review ?? 0,
    needsYou: decision + websites + credits,
    /** False until every part of `needsYou` has arrived: a sum of half of them reads as a real number. */
    ready: [status, usage, sites, checking, parked].every((q) => q.data !== undefined),
    decision,
    websites,
    credits,
  };
}
