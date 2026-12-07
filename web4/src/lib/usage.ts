import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../api/client";

/** The plan, the credits left and whether the engine may work. Read again every minute. */
export const useUsage = () => useQuery({ queryKey: ["usage"], queryFn: () => ok(client.GET("/api/usage")), refetchInterval: 60_000 });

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
  const credits = Object.values(usage.data?.waiting_leads ?? {}).reduce((sum, n) => sum + n, 0) + (usage.data?.waiting_rows ?? 0);
  const decision = status.data?.buckets?.decision ?? 0;
  const websites = sites.data?.length ?? 0;
  return {
    status,
    review: status.data?.waiting_for_review ?? 0,
    needsYou: decision + websites + credits,
    decision,
    websites,
    credits,
  };
}
