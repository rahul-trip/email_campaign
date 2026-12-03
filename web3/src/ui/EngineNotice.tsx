import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../api/client";
import { useWhen } from "../lib/words";
import { Callout } from "./compat";

/** Whether the workspace's engine (its automatic work) runs, and who stopped it. */
export const useEngine = () => useQuery({ queryKey: ["engine"], queryFn: () => ok(client.GET("/api/engine")), refetchInterval: 30000 });

/** What everyone sees while the engine is stopped. */
export function EngineStopped({ where }: { where?: string }) {
  const engine = useEngine();
  const when = useWhen();
  const e = engine.data;
  if (!e || e.running) return null;
  return (
    <Callout tone="attention" title={e.stopped_by === "platform" ? "Outbound's staff stopped the engine" : "The engine is stopped"} className="mb-5">
      {e.stopped_by === "platform" ? "Contact support to start it again. " : ""}
      Nothing moves by itself{e.stopped_at ? ` since ${when(e.stopped_at)}` : ""}: no research, writing, retries or discovery. A run you start {where ?? "here"} still runs, and opt-outs and bounces are still handled.
    </Callout>
  );
}

