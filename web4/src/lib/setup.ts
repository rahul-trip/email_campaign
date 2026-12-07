import { useQuery } from "@tanstack/react-query";
import { client, ok, type Schemas } from "../api/client";

export type SetupItem = Schemas["SetupItemOut"];

/** What the workspace still has to set up, from the server (one list, used everywhere). */
export const useSetup = () => useQuery({ queryKey: ["setup"], queryFn: () => ok(client.GET("/api/setup")), staleTime: 10_000 });

/**
 * Setup is done. For a job seeker that is the résumé, the profile, the signature and the job search:
 * the mailbox is asked for on their first approval, so nothing nags about it before then.
 */
export function setupDone(kind: string | null | undefined, data: { done: boolean; items: SetupItem[] } | undefined): boolean {
  if (!data) return false;
  if (kind !== "job_seeker") return data.done;
  const ok = new Set(data.items.filter((i) => i.status === "ok").map((i) => i.key));
  return ["sources", "profile", "signature", "campaign"].every((k) => ok.has(k));
}
