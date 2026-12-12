import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useEffect } from "react";
import { client, ok } from "../api/client";
import { buttonClass } from "../ui/core";
import { Notice } from "../ui/Notice";
import { useSay } from "../lib/words";
import { useMode } from "../mode/ModeContext";
import { ProfileMeTab, SecurityTab } from "./settings/Account";
import { ChatAppsTab, TokensTab } from "./settings/ChatApps";
import { LimitsTab } from "./settings/Limits";
import { MailboxesTab } from "./settings/Mailboxes";
import { MessagesTab } from "./settings/Messages";
import { SettingsLayout, TABS, firstTab, visibleItems, type Tab } from "./settings/nav";
import { useAdmin } from "./settings/parts";
import { PlanTab } from "./settings/Plan";
import { ProfileTab } from "./settings/Profile";
import { SetupCheck } from "./settings/SetupCheck";
import { TeamTab } from "./settings/Team";
import { WebhookTab } from "./settings/Webhook";

/** Links from web3 and from the server name these tabs; they still land somewhere sensible. */
const LEGACY: { [old: string]: Tab } = { profile: "sender", integrations: "chat", account: "security" };

// Setup check carries its own heading and line, as designed.
const SUBTITLE: Record<Tab, string | undefined> = {
  setup: undefined,
  sender: "Who the writer is in every message.",
  mailboxes: "Where approved messages are saved as drafts.",
  limits: "What the engine may do by itself, and how safe the messages are.",
  team: "Who works in this workspace, and what they may do.",
  plan: undefined, // the page names itself, as designed (screen 99)
  chat: "Use this workspace from Claude, ChatGPT and other apps.",
  webhook: "Let another system add companies here.",
  tokens: "Personal tokens for tools that cannot sign in.",
  me: "You, and how the app looks for you.",
  security: "Your password and where you are signed in.",
  messages: undefined, // the tab names itself, with its Ask the team button
};

export function SettingsPage() {
  const { mode } = useMode();
  const { tab: asked } = useSearch({ strict: false }) as { tab?: string };
  const navigate = useNavigate();
  const admin = useAdmin();
  const say = useSay();
  const mapped = asked ? (LEGACY[asked] ?? asked) : undefined;
  const allowed = visibleItems(admin).flatMap((g) => g.items.map((i) => i.place));
  const wanted = (TABS as readonly string[]).includes(mapped ?? "") ? (mapped as Tab) : undefined;
  const locked = Boolean(wanted) && !allowed.includes(wanted as Tab);
  const tab: Tab = wanted && allowed.includes(wanted) ? wanted : firstTab(admin);
  // A legacy or hidden tab in the address is replaced by the one shown, so a reload lands on it.
  useEffect(() => {
    if (asked !== tab && !locked) void navigate({ to: "/settings", search: { tab }, replace: true });
  }, [asked, tab, navigate]);
  const setup = useQuery({ queryKey: ["setup"], queryFn: () => ok(client.GET("/api/setup")), enabled: admin });
  const left = setup.data && !setup.data.done ? setup.data.items.filter((i) => i.status !== "ok").length : 0;
  return (
    <SettingsLayout active={tab} subtitle={!locked && tab === "sender" && mode === "job" ? undefined : SUBTITLE[tab]}>
      {/* Setup check is the whole list, so the short reminder is not repeated there. */}
      {left > 0 && tab !== "setup" && (
        <Notice
          tone="warn"
          title={`${left} setup ${left === 1 ? "step is" : "steps are"} still open`}
          action={
            <Link to="/onboarding" className={buttonClass("secondary", "sm")}>
              Finish setup
            </Link>
          }
        >
          {setup.data?.next ? setup.data.next.title : say("The engine works best with everything in place.", "Outbound works best with everything in place.")}
        </Notice>
      )}
      {locked && <Notice tone="warn" title="Admins only">Admins of this workspace connect chat apps and tokens. Ask one of them.</Notice>}
      {!locked && tab === "setup" && <SetupCheck />}
      {tab === "sender" && <ProfileTab />}
      {!locked && tab === "mailboxes" && <MailboxesTab />}
      {!locked && tab === "limits" && <LimitsTab />}
      {!locked && tab === "team" && <TeamTab />}
      {!locked && tab === "plan" && <PlanTab />}
      {!locked && tab === "chat" && <ChatAppsTab />}
      {!locked && tab === "webhook" && <WebhookTab />}
      {!locked && tab === "tokens" && <TokensTab />}
      {!locked && tab === "me" && <ProfileMeTab />}
      {!locked && tab === "security" && <SecurityTab />}
      {!locked && tab === "messages" && <MessagesTab />}
    </SettingsLayout>
  );
}
