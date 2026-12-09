import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../api/client";

/** "none" (no mailbox), "broken" (every one needs connecting again), or "ok"; undefined until known. */
export function useMailboxState(): "none" | "broken" | "ok" | undefined {
  const boxes = useQuery({ queryKey: ["mailboxes"], queryFn: () => ok(client.GET("/api/mailboxes")), staleTime: 30_000 });
  if (!boxes.data) return undefined;
  if (boxes.data.length === 0) return "none";
  return boxes.data.every((b) => b.status === "needs_reconnect" || b.status === "error") ? "broken" : "ok";
}
