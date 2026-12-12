/** The Settings frame: a sub-menu in groups by who changes what, shared by Settings and Do not contact. */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { client, ok } from "../../api/client";
import { recordNudge, useChatAppsNew } from "../../lib/chatApps";
import { useMyConversations } from "../../lib/conversations";
import { cx } from "../../lib/cx";
import { useMode } from "../../mode/ModeContext";
import { PageHeader } from "../../ui/core";
import { NewChip } from "../../ui/NewChip";
import { useAdmin } from "./parts";

export const TABS = ["setup", "sender", "mailboxes", "limits", "team", "plan", "chat", "webhook", "tokens", "me", "security", "messages"] as const;
export type Tab = (typeof TABS)[number];
export type Place = Tab | "dnc" | "policies";

/** `admin`: only workspace admins see it, because the server refuses anyone else even a read. */
/** `rules`: only while the country rules apply to the workspace (staff switch them on; decision 47). */
type Item = { place: Place; label: string; admin?: boolean; rules?: boolean };
type Group = { id: string; label: string; admin: boolean; items: Item[] };

const GROUPS: Group[] = [
  {
    id: "workspace",
    label: "Workspace",
    admin: false,
    items: [
      { place: "setup", label: "Setup check" },
      { place: "sender", label: "Sender profile" },
      { place: "mailboxes", label: "Mailboxes" },
      { place: "limits", label: "Sending limits" },
      { place: "dnc", label: "Do not contact" },
      { place: "policies", label: "Policies & privacy", rules: true },
    ],
  },
  { id: "team", label: "Team", admin: false, items: [{ place: "team", label: "People & roles" }] },
  // Members read their plan and may ask for credits (the server allows both with a read permission).
  { id: "billing", label: "Billing", admin: false, items: [{ place: "plan", label: "Plan & credits" }] },
  {
    id: "developer",
    label: "Developer",
    admin: true,
    items: [
      { place: "chat", label: "Chat apps" },
      { place: "webhook", label: "Webhook" },
      { place: "tokens", label: "API tokens" },
    ],
  },
  {
    id: "account",
    label: "Your account",
    admin: false,
    items: [
      { place: "me", label: "Name & look" },
      { place: "security", label: "Password & sessions" },
      { place: "messages", label: "Messages" },
    ],
  },
];

/**
 * What a person may open. Members and staff looking in read the workspace settings (the server
 * lets them read); each page then says what they may change. Billing and developer pages stay
 * with admins.
 */
export function visibleItems(admin: boolean, rulesOn = false): { group: Group; items: Item[] }[] {
  return GROUPS.filter((g) => admin || !g.admin)
    .map((group) => ({ group, items: group.items.filter((i) => (admin || !i.admin) && (rulesOn || !i.rules)) }))
    .filter((g) => g.items.length > 0);
}

/** The first place worth opening: admins start at their profile, members at their mailbox. */
export const firstTab = (admin: boolean): Tab => (admin ? "sender" : "mailboxes");

export function SettingsLayout({ active, title = "Settings", subtitle, children }: { active: Place; title?: string; subtitle?: ReactNode; children: ReactNode }) {
  const admin = useAdmin();
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const { mode } = useMode();
  const groups = visibleItems(admin, settings.data?.country_rules === "on");
  const chatNew = useChatAppsNew();
  // Answers from the team the person has not closed: the Messages badge.
  const answered = (useMyConversations().data ?? []).filter((c) => c.status === "answered").length;
  // A job seeker is the sender: the section is about them, as its own page says.
  const labelOf = (item: Item) => (item.place === "sender" ? (mode === "job" ? "Your profile" : "Your company") : item.label);
  return (
    <>
      <PageHeader title={title} subtitle={subtitle} />
      <div className="grid gap-6 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <nav aria-label="Settings sections" className="lg:sticky lg:top-4 lg:self-start">
          <div className="flex flex-wrap gap-x-8 gap-y-4 lg:block lg:space-y-5">
            {groups.map(({ group, items }) => (
              <div key={group.id}>
                <div className="mb-1 px-3 text-label font-semibold tracking-wide text-muted uppercase">{group.label}</div>
                <ul>
                  {items.map((item) => {
                    const on = item.place === active;
                    const cls = cx(
                      "flex min-h-9 items-center rounded-lg px-3 text-body font-medium transition-colors duration-150 pointer-coarse:min-h-11",
                      on ? "bg-primary-soft text-primary-on-soft" : "text-ink-2 hover:bg-surface-2 hover:text-ink",
                    );
                    return (
                      <li key={item.place}>
                        {item.place === "dnc" || item.place === "policies" ? (
                          <Link to="/compliance" search={item.place === "policies" ? { view: "policies" } : {}} aria-current={on ? "page" : undefined} className={cls}>
                            {labelOf(item)}
                          </Link>
                        ) : (
                          <Link
                            to="/settings"
                            search={{ tab: item.place }}
                            aria-current={on ? "page" : undefined}
                            onClick={item.place === "chat" && chatNew ? () => recordNudge("settings_tab") : undefined}
                            className={cx(cls, ((item.place === "chat" && chatNew) || (item.place === "messages" && answered > 0)) && "justify-between gap-2")}
                          >
                            {labelOf(item)}
                            {item.place === "chat" && chatNew && <NewChip />}
                            {item.place === "messages" && answered > 0 && (
                              <span className="tnum ml-auto rounded-full bg-primary px-1.5 text-label font-semibold text-primary-ink" aria-label={`${answered} answered`}>
                                {answered}
                              </span>
                            )}
                          </Link>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
            {!admin && (
              <div>
                <div className="mb-1 px-3 text-label font-semibold tracking-wide text-muted uppercase">Developer</div>
                <p className="px-3 text-small text-muted">Admins of this workspace connect chat apps and tokens.</p>
              </div>
            )}
          </div>
        </nav>
        <div className="min-w-0 space-y-4">{children}</div>
      </div>
    </>
  );
}
