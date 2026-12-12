/** A customer's page, tab "Requests and messages": everything its people asked the team, open first, opening the notice board's own panel. */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useCallback, useRef } from "react";
import { client, ok } from "../../api/client";
import type { ConversationItem } from "../../lib/conversations";
import { useParam } from "../nav";
import { Gate } from "../kit";
import { close, useCustomers } from "./actions";
import { quickFor } from "./Board";
import { BoardPanel } from "./Panel";
import { BoardRow } from "./Row";
import { UndoToast, useUndo } from "./undo";

export function CustomerRequests({ workspaceId }: { workspaceId: string }) {
  const queryClient = useQueryClient();
  const list = useQuery({
    queryKey: ["admin", "customer-conversations", workspaceId],
    queryFn: () => ok(client.GET("/api/admin/customers/{workspace_id}/conversations", { params: { path: { workspace_id: workspaceId } } })),
  });
  const customers = useCustomers();
  const refresh = useCallback(() => queryClient.invalidateQueries({ queryKey: ["admin"] }), [queryClient]);
  const { queue, undo, pending, hidden } = useUndo(refresh);
  const [thread, setThread] = useParam("thread", "");
  const replyRef = useRef<HTMLTextAreaElement | null>(null);
  return (
    <>
      <Gate query={list} rows={3}>
        {(all) => {
          const shown = all.filter((i) => !hidden.has(i.id));
          const open = shown.filter((i) => i.status !== "done");
          const past = shown.filter((i) => i.status === "done");
          const opened = shown.find((i) => i.id === thread) ?? open[0];
          const reply = (item: ConversationItem) => {
            setThread(item.id);
            window.setTimeout(() => replyRef.current?.focus(), 300);
          };
          const row = (item: ConversationItem) => (
            <BoardRow
              key={item.id}
              item={item}
              open={item.id === opened?.id}
              onOpen={() => setThread(item.id)}
              closed={item.status === "done"}
              quick={quickFor(item, customers.get(workspaceId), queue, () => reply(item))}
              onDone={item.status !== "done" ? () => queue(close([item], "done")) : undefined}
            />
          );
          if (!all.length) return <p className="card px-4 py-3 text-body text-muted">Nobody here has asked the team anything yet.</p>;
          return (
            <div className="grid items-start gap-4 lg:grid-cols-[minmax(20rem,5fr)_minmax(0,6fr)]">
              <div className="min-w-0 space-y-3">
                <h2 className="text-small font-semibold text-muted">Open conversations</h2>
                {open.length ? <ul className="overflow-hidden rounded-xl border border-line bg-surface">{open.map(row)}</ul> : <p className="text-body text-muted">None open.</p>}
                {past.length > 0 && (
                  <details className="group" open={Boolean(opened && opened.status === "done")}>
                    <summary className="flex min-h-10 cursor-pointer list-none items-center justify-between rounded-lg px-2 text-body font-semibold text-ink-2 hover:bg-surface-2">
                      Past ({past.length})
                      <ChevronRight className="size-4 transition-transform duration-150 group-open:rotate-90" aria-hidden />
                    </summary>
                    <ul className="mt-2 overflow-hidden rounded-xl border border-line bg-surface">{past.map(row)}</ul>
                  </details>
                )}
              </div>
              <div className="min-w-0">{opened && <BoardPanel key={opened.id} item={opened} queue={queue} replyRef={replyRef} />}</div>
            </div>
          );
        }}
      </Gate>
      <UndoToast pending={pending} onUndo={undo} />
    </>
  );
}
