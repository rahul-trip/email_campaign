/**
 * What happened in this workspace: the person's latest notifications, unread ones marked. The API
 * keeps no "last visit", only read or unread. Marking all read without an id would also read the
 * notices of other workspaces, so that is only done when there are none unread elsewhere.
 * "See all activity" opens the bell in the top bar, which lists every notice.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../../api/client";
import { useCurrent } from "../../app/session";
import { cx } from "../../lib/cx";
import { shortDay } from "../../lib/format";
import { useMode } from "../../mode/ModeContext";
import { ErrorState } from "../../ui/core";
import { describe, FEED_KINDS, type Notice } from "./notices";
import { LINK, Panel, Rows } from "./parts";
import { poll } from "../../lib/poll";

const SHOWN = 5;

/** The bell is the frame's; pressing its button is the one way in that needs no change to the frame. */
const openBell = () =>
  document
    .querySelector<HTMLButtonElement>(
      'header button[aria-haspopup="dialog"][aria-label^="Notifications"]',
    )
    ?.click();

/** "09:12" today, "Yesterday", then "5 Dec". */
function stamp(iso: string): string {
  const date = new Date(iso);
  const day = new Date();
  if (date.toDateString() === day.toDateString())
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  day.setDate(day.getDate() - 1);
  return date.toDateString() === day.toDateString()
    ? "Yesterday"
    : shortDay(iso);
}

export function Activity() {
  const { workspace } = useCurrent();
  const { words } = useMode();
  const queryClient = useQueryClient();
  const notices = useQuery({
    queryKey: ["notifications", workspace.id],
    queryFn: () =>
      ok(
        client.GET("/api/me/notifications", {
          params: { query: { workspace_id: workspace.id } },
        }),
      ),
    ...poll.lists,
  });
  const mine = (notices.data?.items ?? []).filter(
    (n) =>
      FEED_KINDS.has(n.kind) &&
      (!n.workspace_id || n.workspace_id === workspace.id),
  );
  const unread = mine.filter((n) => !n.read);
  const mark = (id: string | null) =>
    ok(client.POST("/api/me/notifications/read", { body: { id } }));
  const settled = () =>
    void queryClient.invalidateQueries({ queryKey: ["notifications"] });
  const one = useMutation({ mutationFn: mark, onSettled: settled });
  const all = useMutation({
    mutationFn: async () => {
      if (notices.data?.unread === unread.length) await mark(null);
      else await Promise.all(unread.map((n) => mark(n.id)));
    },
    onSettled: settled,
  });

  const row = (n: Notice) => {
    const said = describe(n, workspace.kind);
    const Icon = said.icon;
    const inside = (
      <>
        <span
          aria-hidden
          className={cx(
            "size-2 shrink-0 rounded-full",
            !n.read && "bg-primary",
          )}
        />
        <Icon className={cx("size-4 shrink-0", said.tone)} aria-hidden />
        <span
          className={cx(
            "min-w-0 flex-1 text-body break-words text-ink",
            !n.read && "font-semibold",
          )}
        >
          {!n.read && <span className="sr-only">Unread: </span>}
          {said.title}
        </span>
        <time
          dateTime={n.created_at}
          className="tnum shrink-0 text-small text-muted"
        >
          {stamp(n.created_at)}
        </time>
      </>
    );
    const shape =
      "flex min-h-12 w-full items-center gap-3 rounded-md py-2.5 text-left";
    const hover = cx(shape, "hover:bg-surface-2");
    const read = () => {
      if (!n.read) one.mutate(n.id);
    };
    const to = said.to;
    if (!to) return <div className={shape}>{inside}</div>;
    if ("url" in to)
      return (
        <a href={to.url} onClick={read} className={hover}>
          {inside}
        </a>
      );
    return (
      <Link
        to={to.path}
        search={to.search as never}
        onClick={read}
        className={hover}
      >
        {inside}
      </Link>
    );
  };

  return (
    <Panel
      id="happened"
      title="What happened"
      aside={
        unread.length > 0 && (
          <span className="tnum text-small text-muted">
            {unread.length} unread
          </span>
        )
      }
    >
      {notices.isError && !notices.data ? (
        <ErrorState onRetry={() => void notices.refetch()} />
      ) : !notices.data ? (
        <Rows label="Loading what happened" />
      ) : mine.length === 0 ? (
        <p className="py-3 text-body text-muted">
          Nothing yet. Ready {words.messages.toLowerCase()} and finished
          searches show here.
        </p>
      ) : (
        <>
          <ul className="divide-y divide-line">
            {mine.slice(0, SHOWN).map((n) => (
              <li key={n.id}>{row(n)}</li>
            ))}
          </ul>
          <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-line pt-3">
            <button type="button" className={LINK} onClick={openBell}>
              See all activity
            </button>
            {unread.length > 0 && (
              <button
                type="button"
                className={LINK}
                disabled={all.isPending}
                onClick={() => all.mutate()}
              >
                Mark all read
              </button>
            )}
            {all.isError && (
              <span role="alert" className="text-small text-error">
                That didn't save. Try again.
              </span>
            )}
          </div>
        </>
      )}
    </Panel>
  );
}
