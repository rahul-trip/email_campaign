import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../api/client";

/** The plan, the credits left and whether the engine may work. Read again every minute. */
export const useUsage = () => useQuery({ queryKey: ["usage"], queryFn: () => ok(client.GET("/api/usage")), refetchInterval: 60_000 });

/** What a person can act on right now: drafts to approve and companies that need a decision. */
export function useCounts() {
  const status = useQuery({
    queryKey: ["status"],
    queryFn: () => ok(client.GET("/api/status")),
    refetchInterval: 20_000,
    refetchIntervalInBackground: false,
  });
  return {
    status,
    review: status.data?.waiting_for_review ?? 0,
    needsYou: status.data?.buckets?.decision ?? 0,
  };
}
