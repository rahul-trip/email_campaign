import { Tooltip } from "../ui/Tooltip";
import { hint } from "../lib/hints";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { Bell as BellIcon, ChevronDown, ChevronRight } from "lucide-react";
import { useCallback, useContext, useRef, useState } from "react";
import { client, ok } from "../api/client";
import { cx } from "../lib/cx";
import { shortDay } from "../lib/format";
import { alertFacts, alertText, describe, str, TONE, type Notice, type Target } from "../lib/notices";
import { DICTIONARY, modeOf } from "../mode/dictionary";
import { Button } from "../ui/core";
import { panelClass, useDismiss, type MenuProps } from "./menus";
import {
  CurrentContext,
  go,
  inWorkspace,
  rememberWorkspace,
  useMe,
} from "./session";
import { poll } from "../lib/poll";

const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();
const clock = (date: Date) =>
  date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

/** "10:42" today, "Yesterday 17:02", then "5 Dec". */
function stamp(iso: string): string {
  const date = new Date(iso);
  const now = new Date();
  if (sameDay(date, now)) return clock(date);
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(date, yesterday)) return `Yesterday ${clock(date)}`;
  return shortDay(iso);
}

/**
 * The bell in the top bar: what happened that a person should see, today first, each with a way to it.
 * Also in the admin console, outside any workspace: there a notice about a workspace opens it with a full load.
 */
export function Bell({ open, onOpen }: MenuProps) {
  const current = useContext(CurrentContext);
  const meQuery = useMe();
  const me = current?.me ?? meQuery.data;
  const workspace = current?.workspace ?? null;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const root = useRef<HTMLDivElement>(null);
  const close = useCallback(() => onOpen(false), [onOpen]);
  useDismiss(root, open, close);
  // A staff alert opens in place: its facts are the point, and the console has no page for it.
  const [expanded, setExpanded] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const notices = useQuery({
    queryKey: ["notifications", workspace?.id ?? null],
    queryFn: () =>
      ok(
        client.GET("/api/me/notifications", {
          params: { query: { workspace_id: workspace?.id ?? null } },
        }),
      ),
    ...poll.lists,
  });
  const read = useMutation({
    mutationFn: (id: string | null) =>
      ok(client.POST("/api/me/notifications/read", { body: { id } })),
    onSuccess: () =>
      void queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const unread = notices.data?.unread ?? 0;
  const items = notices.data?.items ?? [];
  const kindOf = (n: Notice) =>
    me?.workspaces.find((w) => w.id === n.workspace_id)?.kind ??
    (workspace && n.workspace_id === workspace.id ? workspace.kind : undefined);

  const follow = (n: Notice, to: Target) => {
    if (!n.read) read.mutate(n.id);
    close();
    if (!to) return;
    if ("url" in to) return go(to.url);
    const slug =
      str(n.data.slug) ??
      me?.workspaces.find((w) => w.id === n.workspace_id)?.slug ??
      null;
    // A notice about another workspace opens that workspace, with a full load.
    if (!workspace && !slug) return;
    if (slug && slug !== workspace?.slug) {
      rememberWorkspace(slug);
      const query = to.search
        ? `?${new URLSearchParams(to.search).toString()}`
        : "";
      return go(`${inWorkspace(slug, to.path)}${query}`);
    }
    void navigate({ to: to.path, search: to.search as never });
  };

  const today = new Date();
  const groups = [
    {
      label: "Today",
      rows: items.filter((n) => sameDay(new Date(n.created_at), today)),
    },
    {
      label: "Earlier",
      rows: items.filter((n) => !sameDay(new Date(n.created_at), today)),
    },
  ].filter((g) => g.rows.length > 0);

  return (
    <div ref={root} className="relative">
      <Tooltip text={hint("bell")} disabled={open}>
        <button
          type="button"
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-label={
            unread ? `Notifications, ${unread} unread` : "Notifications"
          }
          onClick={() => onOpen(!open)}
          className={cx(
            "relative flex size-10 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2 hover:text-ink",
            open && "bg-surface-2",
          )}
        >
          <BellIcon className="size-5" aria-hidden />
          {unread > 0 && (
            <span className="tnum absolute top-0.5 right-0.5 min-w-4.5 rounded-full bg-error-dot px-1 text-center text-label leading-4.5 font-semibold text-on-fill">
              {unread > 99 ? "99+" : unread}
            </span>
          )}
        </button>
      </Tooltip>
      {open && (
        <div
          role="dialog"
          aria-label="Notifications"
          // On a phone the panel spans the screen under the top bar instead of hanging off the bell.
          className={cx(
            panelClass,
            "animate-none fixed inset-x-4 top-16 sm:absolute sm:inset-x-auto sm:top-full sm:right-0 sm:w-[400px]",
          )}
        >
          <div className="flex min-h-14 items-center justify-between border-b border-line px-5">
            <h2 className="text-heading font-semibold text-ink">
              Notifications
            </h2>
            {unread > 0 && (
              <button
                type="button"
                onClick={() => read.mutate(null)}
                disabled={read.isPending}
                className="rounded-md px-1 text-body font-medium text-primary-on-soft hover:underline disabled:opacity-50"
              >
                Mark all read
              </button>
            )}
          </div>
          <div className="max-h-[min(32rem,65dvh)] overflow-y-auto">
            {notices.isPending ? (
              <div
                role="status"
                aria-label="Loading notifications"
                className="space-y-3 p-5"
              >
                {[0, 1, 2].map((i) => (
                  <div
                    key={i}
                    aria-hidden
                    className="shimmer h-12 rounded-lg"
                  />
                ))}
              </div>
            ) : notices.isError ? (
              <div
                role="alert"
                className="flex flex-col items-center gap-3 px-5 py-8 text-center"
              >
                <p className="text-body text-ink">
                  We couldn't load your notifications.
                </p>
                <Button size="sm" onClick={() => void notices.refetch()}>
                  Try again
                </Button>
              </div>
            ) : groups.length === 0 ? (
              <div className="px-5 py-8 text-center">
                <p className="text-body font-semibold text-ink">Nothing new</p>
                <p className="mt-1 text-small text-muted">
                  When {DICTIONARY[modeOf(workspace?.kind)].messages.toLowerCase()} are ready or a search finishes, it shows here.
                </p>
              </div>
            ) : (
              groups.map((group) => (
                <section key={group.label} aria-label={group.label}>
                  <h3 className="px-5 pt-4 pb-2 text-label font-semibold tracking-wide text-muted uppercase">
                    {group.label}
                  </h3>
                  <ul className="divide-y divide-line border-t border-line">
                    {group.rows.map((n) => {
                      const said = describe(n, kindOf(n));
                      const other =
                        n.workspace_id && n.workspace_id !== workspace?.id
                          ? str(n.data.workspace_name)
                          : null;
                      const detail = [
                        said.detail,
                        other &&
                        n.kind !== "join_approved" &&
                        n.kind !== "join_rejected"
                          ? other
                          : null,
                        stamp(n.created_at),
                      ]
                        .filter(Boolean)
                        .join(" · ");
                      const Icon = said.icon;
                      const facts = alertFacts(n);
                      const isOpen = facts !== null && expanded === n.id;
                      return (
                        <li key={n.id}>
                          <button
                            type="button"
                            aria-expanded={facts ? isOpen : undefined}
                            onClick={() => {
                              if (!facts) return follow(n, said.to);
                              if (!n.read) read.mutate(n.id);
                              setExpanded(isOpen ? null : n.id);
                            }}
                            className={cx(
                              "flex w-full items-center gap-3 py-3 pr-4 pl-3 text-left hover:bg-surface-3",
                              !n.read && "bg-surface-2",
                            )}
                          >
                            <span
                              aria-hidden
                              className={cx(
                                "size-2 shrink-0 rounded-full",
                                !n.read && "bg-primary",
                              )}
                            />
                            <span
                              className={cx(
                                "flex size-8 shrink-0 items-center justify-center rounded-full",
                                TONE[said.tone],
                              )}
                            >
                              <Icon className="size-4" aria-hidden />
                            </span>
                            <span className="min-w-0 flex-1">
                              <span className="block text-body font-semibold text-ink">
                                {!n.read && (
                                  <span className="sr-only">Unread: </span>
                                )}
                                {said.title}
                              </span>
                              <span className="block text-small text-ink-2">
                                {detail}
                              </span>
                            </span>
                            {facts ? (
                              <ChevronDown
                                className={cx(
                                  "size-4 shrink-0 text-muted transition-transform duration-150",
                                  isOpen && "rotate-180",
                                )}
                                aria-hidden
                              />
                            ) : (
                              said.to && (
                                <ChevronRight
                                  className="size-4 shrink-0 text-muted"
                                  aria-hidden
                                />
                              )
                            )}
                          </button>
                          {isOpen && facts && (
                            <div className="space-y-3 border-t border-line bg-surface-2 px-5 py-4">
                              <dl className="space-y-2">
                                {facts.map(([label, value]) => (
                                  <div key={label}>
                                    <dt className="text-label font-semibold tracking-wide text-muted uppercase">
                                      {label}
                                    </dt>
                                    <dd
                                      className={cx(
                                        "text-small break-words text-ink",
                                        (label === "Message" || label === "In the code") &&
                                          "font-mono",
                                      )}
                                    >
                                      {value}
                                    </dd>
                                  </div>
                                ))}
                              </dl>
                              <div className="flex flex-wrap gap-2">
                                <Button
                                  size="sm"
                                  onClick={() => {
                                    void navigator.clipboard
                                      ?.writeText(alertText(said.title, said.detail, facts))
                                      .then(() => setCopied(n.id));
                                  }}
                                >
                                  {copied === n.id ? "Copied" : "Copy details"}
                                </Button>
                                <Button size="sm" onClick={() => follow(n, said.to)}>
                                  Open admin console
                                </Button>
                              </div>
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </section>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
