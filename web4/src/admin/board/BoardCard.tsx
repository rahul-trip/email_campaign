/** The notice board on the console's Overview: people waiting and platform notices counted apart, and the three newest things people asked. */
import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../../api/client";
import { kindLabel } from "../../lib/conversations";
import { ago } from "../../lib/format";
import { poll } from "../../lib/poll";
import { cx } from "../../lib/cx";
import { KindChip } from "../../ui/ConversationStatus";
import { Section } from "../kit";
import { A } from "../nav";
import { useBoardCounts } from "./Board";

const open = "shrink-0 text-small font-semibold text-primary hover:underline";

export function BoardCard() {
  const counts = useBoardCounts();
  const people = useQuery({ queryKey: ["admin", "board", "people", ""], queryFn: () => ok(client.GET("/api/admin/board", { params: { query: { filter: "people" } } })), ...poll.lists });
  const waiting = counts.data?.people_waiting ?? 0;
  const notices = counts.data?.platform_open ?? 0;
  const newest = (people.data ?? []).slice(0, 3);
  return (
    <Section title="Notice board" actions={<A to="/board" className={open}>Open the board</A>}>
      {counts.isError ? (
        <p className="text-body text-muted">Not known right now.</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] sm:items-center">
          <div className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-2 text-title font-semibold text-ink">
              <span aria-hidden className={cx("size-2.5 rounded-full", waiting ? "bg-attention-dot" : "bg-good-dot")} />
              <span className="tnum">{waiting}</span> {waiting === 1 ? "person waiting" : "people waiting"}
            </span>
            <A to="/board" className={open}>
              Open
            </A>
          </div>
          <span aria-hidden className="hidden h-8 w-px bg-line sm:block" />
          <div className="flex items-center justify-between gap-3">
            <span className="text-body text-ink-2">
              <span className="tnum">{notices}</span> {notices === 1 ? "platform notice" : "platform notices"}
            </span>
            <A to="/board" search={{ tab: "platform" }} className={open}>
              Open
            </A>
          </div>
        </div>
      )}
      {newest.length > 0 ? (
        <ul className="mt-4 divide-y divide-line border-t border-line">
          {newest.map((item) => (
            <li key={item.id}>
              <A to="/board" search={{ thread: item.id }} className="flex min-h-10 items-center gap-3 py-2 text-body text-ink hover:bg-surface-2">
                <KindChip label={kindLabel(item)} />
                <span className="min-w-0 flex-1 truncate">
                  {item.title}
                  {item.workspace_name && <span className="text-muted"> · {item.workspace_name}</span>}
                </span>
                <span className="shrink-0 text-small text-muted">{ago(item.updated_at)}</span>
              </A>
            </li>
          ))}
        </ul>
      ) : (
        people.data && <p className="mt-3 text-body text-muted">Nothing needs you.</p>
      )}
    </Section>
  );
}
