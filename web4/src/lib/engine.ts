import { useQuery } from "@tanstack/react-query";
import { client, ok, type Schemas } from "../api/client";
import { useUsage } from "./usage";

/**
 * Whether automatic work runs, and why not. Two sources, both needed:
 * `GET /api/engine` is the stop a workspace admin or staff set (`workspaces.engine_stop`);
 * `usage.engine` is whether the plan, access and the platform let it run at all.
 */
export type EngineState =
  | { loading: true }
  | { loading: false; running: true }
  | { loading: false; running: false; by: "workspace" | "platform" | "access"; at: string | null };

export function useEngine(): EngineState {
  const usage = useUsage();
  const engine = useQuery({ queryKey: ["engine"], queryFn: () => ok(client.GET("/api/engine")), refetchInterval: 60_000 });
  if (!usage.data || !engine.data) return { loading: true };
  const at = engine.data.stopped_at;
  if (engine.data.stopped_by === "workspace") return { loading: false, running: false, by: "workspace", at };
  if (engine.data.stopped_by === "platform") return { loading: false, running: false, by: "platform", at };
  if (!usage.data.engine || !engine.data.running) return { loading: false, running: false, by: "access", at };
  return { loading: false, running: true };
}

/**
 * When the next automatic search is, or null when the server says something holds it back: its
 * `next_search` is then only the clock's turn, not a promise.
 */
export const nextSearchAt = (auto: Schemas["AutoDiscoveryOut"] | undefined): string | null =>
  auto && (auto.reason == null || auto.reason === "not_yet" || auto.reason === "recent_run") ? (auto.next_search ?? null) : null;

/** A run still queued after this long means no worker is picking runs up. */
export const WORKER_SILENT_MS = 45_000;

/**
 * The search the worker is on (or should be on) in this workspace. A run still queued after
 * `WORKER_SILENT_MS` means nothing is picking runs up: the worker is not running.
 */
export function useActiveRun() {
  const runs = useQuery({
    queryKey: ["runs"],
    queryFn: () => ok(client.GET("/api/runs")),
    // Quick while something is in flight, so the chip and the banner follow it; slow otherwise.
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "queued" || r.status === "running") ? 5_000 : 30_000),
    refetchIntervalInBackground: false,
  });
  const active = runs.data?.find((r) => r.status === "running") ?? runs.data?.find((r) => r.status === "queued");
  const stuck = active?.status === "queued" && Date.now() - new Date(active.created_at).getTime() > WORKER_SILENT_MS;
  return { active, running: active?.status === "running", queued: active?.status === "queued" && !stuck, stuck: Boolean(stuck) };
}
